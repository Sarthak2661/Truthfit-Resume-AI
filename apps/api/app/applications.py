import re
from collections import Counter
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import selectinload

from apps.api.app.application_common import live_application, matching_profile, owned
from apps.api.app.application_history import applications as history_routes
from apps.api.app.application_journal import applications as journal_routes
from apps.api.app.application_rewrite import applications as rewrite_routes
from apps.api.app.application_submission import applications as submission_routes
from apps.api.app.auth import CurrentUser, get_current_user
from apps.api.app.db import history as ledger
from apps.api.app.db.database import session_scope
from apps.api.app.db.models import AnalysisRun
from apps.api.app.profile_facts import add, fact
from apps.api.app.services import rewrite
from apps.api.app.services.parse_service import _extract_requirements
from source.services.resume_heatmap import redact_personal_details

applications = APIRouter(prefix="/applications", tags=["applications"])


def supported(run):
    matched = (run.result_json or {}).get("skills_analysis", {}).get("matched_skills", [])
    skills = set()
    for item in matched or []:
        if not isinstance(item, dict) or str(item.get("evidence_status")).lower() not in {
            "verified",
            "strong",
            "supported",
        }:
            continue
        skill = str(item.get("skill") or "").strip()
        pattern = r"(?<!\w)" + re.escape(skill) + r"(?!\w)"
        if (
            skill
            and item.get("resume_evidence")
            and all(
                re.search(pattern, text, re.I) for text in (run.resume.redacted_text, run.job.description)
            )
        ):
            skills.add(skill.casefold())
    return sorted(skills)


@applications.get("")
def compare(response: Response, current: CurrentUser = Depends(get_current_user)):
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope() as session:
        rows = []
        previous = {}
        counts = Counter()
        seen_postings = set()
        query = owned(session, current).options(
            selectinload(AnalysisRun.job),
            selectinload(AnalysisRun.resume),
            selectinload(AnalysisRun.skill_gaps),
        )
        v = ledger.versions
        newest = (
            select(func.max(v.c.number))
            .where(ledger.scope(v, AnalysisRun), v.c.number > 0)
            .correlate(AnalysisRun)
            .scalar_subquery()
        )
        query = query.outerjoin(v, ledger.scope(v, AnalysisRun) & (v.c.number == newest)).add_columns(
            v.c.number, v.c.payload["state"].as_string()
        )
        for run, number, state in session.execute(query.order_by(AnalysisRun.created_at.desc())):
            ready = run.status == "completed"
            gaps = sorted({gap.normalized_skill for gap in run.skill_gaps})
            from apps.api.app.application_common import posting_identity

            identity = posting_identity(run)
            if ready and identity not in seen_postings:
                counts.update(gaps)
                seen_postings.add(identity)
            skills = supported(run)
            from apps.api.app.services.analysis_service import jd_hash

            fingerprint = jd_hash(run.job.description)
            previous[run.id] = (fingerprint, (run.result_json or {}).get("role_pack", {}).get("sources", []))
            rows.append(
                dict(
                    id=run.id,
                    company=run.job.company,
                    role=run.job.title,
                    status=(run.result_json or {}).get("tracker", {}).get("status") or run.status,
                    score=run.overall_score if ready else None,
                    supported=skills,
                    gaps=gaps,
                    mandatory=_extract_requirements(run.job.description, False),
                    preferred=_extract_requirements(run.job.description, True),
                    version=number or 0,
                    state=state or "Pending",
                )
            )
        seen = set()
        urls = {}
        from source.services.job_tracker import _posting_url

        for row in reversed(rows):
            fingerprint, sources = previous[row["id"]]
            url = _posting_url(sources[0].get("url", "")) if sources else ""
            row["revision"] = (
                "Revised JD"
                if url and url in urls and urls[url] != fingerprint
                else "Same JD content"
                if fingerprint in seen
                else ""
            )
            seen.add(fingerprint)
            if url:
                urls[url] = fingerprint
        rows.sort(
            key=lambda row: (
                row["score"] is not None,
                len(row["supported"]) / max(1, len(row["supported"]) + len(row["gaps"])),
                row["score"] or 0,
            ),
            reverse=True,
        )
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
        facts = rewrite.inventory(run.resume.redacted_text, run.result_json.get("rewrite_answers", []))
        return {
            "label": " - ".join(filter(None, [run.job.company, run.job.title])),
            "base": run.resume.redacted_text,
            "keywords": (run.result_json.get("role_pack") or {}).get("keywords", []),
            "versions": ledger.history(run),
            "sections": list(dict.fromkeys(v["section"] for v in facts.values())),
            "provider": run.provider,
            "gaps": [g.normalized_skill for g in run.skill_gaps],
        }


@applications.post("/{run_id}")
def save(run_id: str, draft: Draft, current: CurrentUser = Depends(get_current_user)):
    if draft.ready:
        raise HTTPException(422, "Generate and verify a rewrite before approval.")
    with session_scope() as session:
        query = owned(session, current).where(AnalysisRun.id == run_id, AnalysisRun.status == "completed")
        locked = session.scalar(
            update(AnalysisRun).where(query.whereclause).values(status="completed").returning(AnalysisRun.id)
        )
        if not locked:
            raise HTTPException(404, "Completed application unavailable.")
        run = session.get(AnalysisRun, locked)
        history = ledger.history(run)
        if len(history) != draft.version:
            raise HTTPException(409, "A newer version exists. Reopen this application.")
        if not draft.text.strip():
            raise HTTPException(422, "Empty draft.")
        ledger.record(
            session,
            run,
            len(history) + 1,
            dict(
                text=redact_personal_details(draft.text),
                state="Draft",
                saved=datetime.now(timezone.utc).isoformat(),
            ),
        )
        return {"version": len(history) + 1}


class PortalFact(BaseModel):
    model_config = {"extra": "forbid", "str_strip_whitespace": True}
    text: str = Field(min_length=1, max_length=3000)
    confirmed: bool = False


@applications.post("/{run_id}/answer-sources")
def save_portal_fact(run_id: str, body: PortalFact, current: CurrentUser = Depends(get_current_user)):
    if not body.confirmed:
        raise HTTPException(422, "Confirm the fact before saving.")
    with session_scope() as session:
        run = live_application(session, current, run_id)
        expected = matching_profile(session, run)["resume"]["text"]
        item = fact(
            body.text, "professional experience", "chat", "application:" + run.id, status="user_confirmed"
        )
        item["origins"] = [
            dict(
                posting_key=run.posting_key,
                company=run.job.company,
                role=run.job.title,
                requirement="Application follow-up",
                prompt="What did you personally do and verify?",
            )
        ]
    return add(current, item, expected_resume=expected)


@applications.get("/{run_id}/answer-sources")
def answer_sources(
    run_id: str,
    response: Response,
    include_profile: bool = False,
    current: CurrentUser = Depends(get_current_user),
):
    """Serve scoped facts only. Portal questions and declarations stay on the device."""
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope() as session:
        run = live_application(session, current, run_id)
        base = run.resume.redacted_text
        notes = list((run.result_json or {}).get("rewrite_answers", []))
        versions = ledger.history(run)
        approved = ""
        for version in reversed(versions):
            if version.get("state") == "Approved":
                approved = version["text"]
                notes.extend(version.get("follow_ups", []))
                break
        if include_profile:
            profile = matching_profile(session, run)
            notes.extend(
                redact_personal_details(item["text"])
                for item in profile["facts"]
                if item["status"] == "user_confirmed" and item["source"] != "resume"
            )
        facts = rewrite.inventory(base, notes)
        return {"facts": facts, "skills": supported(run), "approved": approved}


applications.include_router(rewrite_routes)

applications.include_router(journal_routes)

applications.include_router(submission_routes)

applications.include_router(history_routes)
