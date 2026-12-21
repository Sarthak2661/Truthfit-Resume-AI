from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select, update

from apps.api.app.db.models import AnalysisRun, MasterResume
from apps.api.app.db.repositories import get_or_create_user
from apps.api.app.profile_facts import active, unpack
from source.services.resume_heatmap import redact_personal_details


def owned(session, current):
    user = get_or_create_user(session, current.subject, current.email)
    return select(AnalysisRun).where(
        AnalysisRun.user_id == user.id,
        AnalysisRun.posting_key.is_not(None),
        AnalysisRun.expires_at > datetime.now(timezone.utc),
    )


def live_application(session, current, run_id, lock=False):
    query = owned(session, current).where(AnalysisRun.id == run_id, AnalysisRun.status == "completed")
    if lock:
        session.execute(update(AnalysisRun).where(query.whereclause).values(status="completed"))
    run = session.scalar(query)
    if not run:
        raise HTTPException(404, "Completed application unavailable.")
    return run


def matching_profile(session, run):
    master = session.get(MasterResume, run.user_id)
    if not active(master):
        raise HTTPException(409, "Save an encrypted master resume before adding evidence.")
    profile = unpack(master)
    if redact_personal_details(profile["resume"]["text"]).strip() != run.resume.redacted_text.strip():
        raise HTTPException(409, "Saved resume differs from this application.")
    return profile


def posting_identity(run):
    result = run.result_json or {}
    if result.get("posting_identity"):
        return result["posting_identity"]
    from source.services.job_tracker import _posting_url

    sources = (result.get("role_pack") or {}).get("sources") or [{}]
    return _posting_url(sources[0].get("url", "")) or run.posting_key
