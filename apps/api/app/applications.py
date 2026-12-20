from collections import Counter
from datetime import datetime, timezone
import re

from fastapi.responses import PlainTextResponse
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from apps.api.app.auth import CurrentUser, get_current_user
from apps.api.app.db.database import session_scope
from apps.api.app.db.models import AnalysisRun, MasterResume
from apps.api.app.profile_facts import active, add, fact, unpack
from apps.api.app.db.repositories import get_or_create_user
from apps.api.app.services.parse_service import _extract_requirements
from apps.api.app.services import resume_builder as builder, rewrite
from source.ai.providers import LLMConfig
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
    return select(AnalysisRun).where(AnalysisRun.user_id == user.id, AnalysisRun.posting_key.is_not(None),
                                     AnalysisRun.expires_at > datetime.now(timezone.utc))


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
        facts = rewrite.inventory(run.resume.redacted_text, run.result_json.get("rewrite_answers", []))
        return {"label": " - ".join(filter(None, [run.job.company, run.job.title])), "base": run.resume.redacted_text, "versions": run.application_versions or [],
                "sections": list(dict.fromkeys(v["section"] for v in facts.values())),
                "provider": run.provider, "gaps": [g.normalized_skill for g in run.skill_gaps]}


@applications.post("/{run_id}")
def save(run_id: str, draft: Draft, current: CurrentUser = Depends(get_current_user)):
    if draft.ready:
        raise HTTPException(422, "Generate and verify a rewrite before approval.")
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
                                    state="Draft",
                                    saved=datetime.now(timezone.utc).isoformat())]
        return {"version": len(history) + 1}


class RewriteRequest(rewrite.Strict):
    version: int = Field(ge=0)
    mode: rewrite.Mode
    sections: list[str] = Field(default_factory=list, max_length=16)
    answers: list[str] = Field(default_factory=list, max_length=12)
    handled_prompts: list[str] = Field(default_factory=list, max_length=300)
    consent: bool


def live_application(session, current, run_id, lock=False):
    query = owned(session, current).where(AnalysisRun.id == run_id, AnalysisRun.status == "completed")
    if lock:
        session.execute(update(AnalysisRun).where(query.whereclause).values(status="completed"))
    run = session.scalar(query)
    if not run:
        raise HTTPException(404, "Completed application unavailable.")
    return run


class PortalFact(BaseModel):
    model_config = {"extra": "forbid", "str_strip_whitespace": True}
    text: str = Field(min_length=1, max_length=3000)
    confirmed: bool = False


def matching_profile(session, run):
    master = session.get(MasterResume, run.user_id)
    if not active(master):
        raise HTTPException(409, "Save an encrypted master resume before adding evidence.")
    profile = unpack(master)
    if redact_personal_details(profile["resume"]["text"]).strip() != run.resume.redacted_text.strip():
        raise HTTPException(409, "Saved resume differs from this application.")
    return profile


@applications.post("/{run_id}/answer-sources")
def save_portal_fact(run_id: str, body: PortalFact, current: CurrentUser = Depends(get_current_user)):
    if not body.confirmed:
        raise HTTPException(422, "Confirm the fact before saving.")
    with session_scope() as session:
        run = live_application(session, current, run_id)
        expected = matching_profile(session, run)["resume"]["text"]
        item = fact(body.text, "professional experience", "chat", "application:" + run.id,
                    status="user_confirmed")
        item["origins"] = [dict(posting_key=run.posting_key, company=run.job.company,
                                role=run.job.title, requirement="Application follow-up",
                                prompt="What did you personally do and verify?")]
    return add(current, item, expected_resume=expected)


@applications.get("/{run_id}/answer-sources")
def answer_sources(run_id: str, response: Response, include_profile: bool = False,
                   current: CurrentUser = Depends(get_current_user)):
    """Serve scoped facts only. Portal questions and declarations stay on the device."""
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope() as session:
        run = live_application(session, current, run_id)
        base = run.resume.redacted_text
        notes = list((run.result_json or {}).get("rewrite_answers", []))
        versions = run.application_versions or []
        approved = ""
        for version in reversed(versions):
            if version.get("state") == "Approved":
                approved = version["text"]
                notes.extend(version.get("follow_ups", []))
                break
        if include_profile:
            profile = matching_profile(session, run)
            notes.extend(redact_personal_details(item["text"]) for item in profile["facts"]
                         if item["status"] == "user_confirmed" and item["source"] != "resume")
        facts = rewrite.inventory(base, notes)
        return {"facts": facts, "skills": supported(run), "approved": approved}


@applications.post("/{run_id}/rewrite")
def rewrite_resume(run_id: str, body: RewriteRequest, current: CurrentUser = Depends(get_current_user)):
    if not body.consent:
        raise HTTPException(400, "Confirm processing by the application provider.")
    if any(len(key) > 256 for key in body.handled_prompts):
        raise HTTPException(422, "Invalid follow-up reference.")
    if sum(map(len, body.answers)) > 5000:
        raise HTTPException(422, "Use at most 5,000 characters for follow-up answers.")
    with session_scope() as session:
        run = live_application(session, current, run_id)
        if len(run.application_versions or []) != body.version:
            raise HTTPException(409, "Reopen this application to load its latest version.")
        base, jd = run.resume.redacted_text, run.job.description
        pack = run.result_json.get("role_pack")
        if not pack:
            raise HTTPException(409, "Run a new analysis with role research before rewriting.")
        config = LLMConfig(provider=run.provider, model=run.model)
        answers = run.result_json.get("rewrite_answers", [])
        facts = rewrite.inventory(base, [*answers, *(redact_personal_details(x) for x in body.answers)])
    if not facts or len(facts) > 200 or sum(len(f["text"]) for f in facts.values()) > 40000:
        raise HTTPException(422, "Use a resume with 1 to 200 evidence lines and at most 40,000 characters.")
    if body.mode == "Custom" and (not body.sections or
            set(body.sections) - {f["section"] for f in facts.values()}):
        raise HTTPException(422, "Select at least one available section.")
    try:
        result = rewrite.generate(config, body.mode, body.sections, facts, pack, jd, base)
    except Exception:
        raise HTTPException(502, "Generation or verification did not finish. No version was approved. Retry later.") from None
    with session_scope() as session:
        run = live_application(session, current, run_id, lock=True)
        history = run.application_versions or []
        if len(history) != body.version:
            raise HTTPException(409, "A newer version exists. Reopen this application.")
        result["saved"] = datetime.now(timezone.utc).isoformat()
        result["handled_prompts"] = list(dict.fromkeys(body.handled_prompts))
        result["follow_ups"] = [redact_personal_details(x) for x in body.answers]
        run.application_versions = [*history, result]
        return result


def verified(run, version):
    history = run.application_versions or []
    if version < 1 or version > len(history):
        raise HTTPException(404, "Version unavailable.")
    entry = history[version - 1]
    if (not entry.get("claims") or entry["state"] not in {"Awaiting approval", "Approved"}
            or len(entry["claims"]) != len(entry["facts"])
            or {c["target"] for c in entry["claims"]} != set(entry["facts"])
            or entry["report"]["unsupported"] or entry["report"]["numerical"]
            or any(c["issues"] for c in entry["claims"])):
        raise HTTPException(409, "Resolve flagged claims and verify a new version first.")
    return entry


@applications.post("/{run_id}/versions/{version}/approve")
def approve(run_id: str, version: int, current: CurrentUser = Depends(get_current_user)):
    with session_scope() as session:
        run = live_application(session, current, run_id, lock=True)
        entry = verified(run, version)
        history = list(run.application_versions)
        history[version-1] = {**entry, "document": builder.structure(entry["text"]), "state": "Approved", "approved_at": datetime.now(timezone.utc).isoformat()}
        run.application_versions = history
        return {"state": "Approved"}


@applications.get("/{run_id}/versions/{version}/export")
def export(run_id: str, version: int, current: CurrentUser = Depends(get_current_user)):
    with session_scope() as session:
        entry = verified(live_application(session, current, run_id), version)
        if entry["state"] != "Approved":
            raise HTTPException(409, "Approve the verified version before export.")
        builder.render(builder.resume(entry, builder.Layout()), builder.Layout(), "txt")
        return PlainTextResponse(entry["text"], headers={"Cache-Control": "private, no-store",
                                 "Content-Disposition": f'attachment; filename="resume-v{version}.txt"'})


@applications.post("/{run_id}/versions/{version}/build/{fmt}")
def build_resume(run_id: str, version: int, fmt: str, layout: builder.Layout,
                 current: CurrentUser = Depends(get_current_user)):
    if fmt not in {*builder.TYPES, "preview"}:
        raise HTTPException(404, "Unknown download format.")
    with session_scope() as session:
        run = live_application(session, current, run_id)
        entry = verified(run, version)
        if entry["state"] != "Approved":
            raise HTTPException(409, "Approve this exact version first.")
        sections = builder.resume(entry, layout)
        master = run.resume.redacted_text
    headers = {"Cache-Control": "private, no-store"}
    if fmt == "preview":
        from fastapi.responses import JSONResponse
        return JSONResponse(builder.preview(sections, layout, master), headers=headers)
    data = builder.render(sections, layout, fmt)
    headers["Content-Disposition"] = f'attachment; filename="resume-v{version}.{fmt}"'
    return Response(data, media_type=builder.TYPES[fmt], headers=headers)


@applications.put("/{run_id}/versions/{version}/layout")
def save_layout(run_id: str, version: int, layout: builder.Layout, current: CurrentUser = Depends(get_current_user)):
    with session_scope() as session:
        run = live_application(session, current, run_id, lock=True)
        entry = verified(run, version)
        if entry["state"] != "Approved":
            raise HTTPException(409, "Approve the version before saving its layout.")
        builder.resume(entry, layout)
        history = list(run.application_versions)
        history[version-1] = {**entry, "layout": layout.model_dump(exclude={"contact_space"})}
        run.application_versions = history
        return {"saved": True}
