from collections import Counter
from datetime import datetime, timezone
import re

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from apps.api.app.auth import CurrentUser, get_current_user
from apps.api.app.db.database import session_scope
from apps.api.app.db.models import AnalysisRun
from apps.api.app.db.repositories import get_or_create_user
from apps.api.app.services.parse_service import _extract_requirements
from source.services.resume_heatmap import redact_personal_details

applications = APIRouter(prefix="/applications", tags=["applications"])


def supported(run):
    matched = (run.result_json or {}).get("skills_analysis", {}).get("matched_skills", [])
    skills = set()
    for item in matched or []:
        if not isinstance(item, dict) or str(item.get("evidence_status")).lower() not in {"verified", "strong", "supported"}:
            continue
        skill = str(item.get("skill") or "").strip()
        pattern = r"(?<!\w)" + re.escape(skill) + r"(?!\w)"
        if skill and item.get("resume_evidence") and all(
            re.search(pattern, text, re.I) for text in (run.resume.redacted_text, run.job.description)
        ):
            skills.add(skill.casefold())
    return sorted(skills)


def owned(session, current):
    user = get_or_create_user(session, current.subject, current.email)
    return select(AnalysisRun).where(AnalysisRun.user_id == user.id, AnalysisRun.posting_key.is_not(None))


@applications.get("")
def compare(response: Response, current: CurrentUser = Depends(get_current_user)):
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope() as session:
        rows = []
        counts = Counter()
        query = owned(session, current).options(
            selectinload(AnalysisRun.job), selectinload(AnalysisRun.resume), selectinload(AnalysisRun.skill_gaps))
        for run in session.scalars(query.order_by(AnalysisRun.created_at.desc())):
            ready = run.status == "completed"
            gaps = sorted({gap.normalized_skill for gap in run.skill_gaps})
            counts.update(gaps)
            skills = supported(run)
            versions = run.application_versions or []
            rows.append(dict(id=run.id, company=run.job.company, role=run.job.title,
                             status=(run.result_json or {}).get("tracker", {}).get("status") or run.status,
                             score=run.overall_score if ready else None,
                             supported=skills, gaps=gaps,
                             mandatory=_extract_requirements(run.job.description, False),
                             preferred=_extract_requirements(run.job.description, True),
                             version=len(versions), state=versions[-1]["state"] if versions else "Pending"))
        rows.sort(key=lambda row: (row["score"] is not None,
                  len(row["supported"]) / max(1, len(row["supported"]) + len(row["gaps"])),
                  row["score"] or 0), reverse=True)
        return {"rows": rows, "recurring": {k: v for k, v in counts.most_common() if v > 1}}


class Draft(BaseModel):
    text: str = Field(min_length=1, max_length=60000)
    ready: bool = False
    version: int = Field(ge=0)


@applications.get("/{run_id}")
def versions(run_id: str, response: Response, current: CurrentUser = Depends(get_current_user)):
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope() as session:
        run = session.scalar(owned(session, current).where(AnalysisRun.id == run_id))
        if not run:
            raise HTTPException(404, "Application unavailable.")
        return {"base": run.resume.redacted_text, "versions": run.application_versions or []}


@applications.post("/{run_id}")
def save(run_id: str, draft: Draft, current: CurrentUser = Depends(get_current_user)):
    with session_scope() as session:
        query = owned(session, current).where(AnalysisRun.id == run_id, AnalysisRun.status == "completed")
        locked = session.scalar(update(AnalysisRun).where(query.whereclause)
                                .values(status="completed").returning(AnalysisRun.id))
        if not locked:
            raise HTTPException(404, "Completed application unavailable.")
        run = session.get(AnalysisRun, locked)
        history = run.application_versions or []
        if len(history) != draft.version:
            raise HTTPException(409, "A newer version exists. Reopen this application.")
        if not draft.text.strip():
            raise HTTPException(422, "Empty draft.")
        run.application_versions = [*history, dict(text=redact_personal_details(draft.text),
                                    state="Ready" if draft.ready else "Draft",
                                    saved=datetime.now(timezone.utc).isoformat())]
        return {"version": len(history) + 1}
