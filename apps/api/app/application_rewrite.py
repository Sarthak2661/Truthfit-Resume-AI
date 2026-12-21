from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import PlainTextResponse
from pydantic import Field
from sqlalchemy import select

from apps.api.app.application_common import live_application
from apps.api.app.auth import CurrentUser, get_current_user
from apps.api.app.db import history as ledger
from apps.api.app.db.database import session_scope
from apps.api.app.services import resume_builder as builder
from apps.api.app.services import rewrite
from source.ai.providers import LLMConfig
from source.ai.errors import SpendingLimitError, public_provider_message
from source.services.resume_heatmap import redact_personal_details

applications = APIRouter()


class RewriteRequest(rewrite.Strict):
    version: int = Field(ge=0)
    mode: rewrite.Mode
    sections: list[str] = Field(default_factory=list, max_length=16)
    answers: list[str] = Field(default_factory=list, max_length=12)
    confirmed_prompts: dict[str, int] = Field(default_factory=dict, max_length=300)
    handled_prompts: list[str] = Field(default_factory=list, max_length=300)
    consent: bool


@applications.post("/{run_id}/rewrite")
def rewrite_resume(run_id: str, body: RewriteRequest, current: CurrentUser = Depends(get_current_user)):
    if not body.consent:
        raise HTTPException(400, "Confirm processing by the application provider.")
    if any(
        k not in body.handled_prompts or not 0 <= i < len(body.answers)
        for k, i in body.confirmed_prompts.items()
    ):
        raise HTTPException(422, "Invalid evidence reference.")
    if any(len(key) > 256 for key in body.handled_prompts):
        raise HTTPException(422, "Invalid follow-up reference.")
    if sum(map(len, body.answers)) > 5000:
        raise HTTPException(422, "Use at most 5,000 characters for follow-up answers.")
    with session_scope() as session:
        run = live_application(session, current, run_id)
        if len(ledger.history(run)) != body.version:
            raise HTTPException(409, "Reopen this application to load its latest version.")
        base, jd = run.resume.redacted_text, run.job.description
        pack = run.result_json.get("role_pack")
        if not pack:
            raise HTTPException(409, "Run a new analysis with role research before rewriting.")
        owner = run.user_id
        config = LLMConfig(provider=run.provider, model=run.model)
        answers = run.result_json.get("rewrite_answers", [])
        facts = rewrite.inventory(base, [*answers, *(redact_personal_details(x) for x in body.answers)])
    if not facts or len(facts) > 200 or sum(len(f["text"]) for f in facts.values()) > 40000:
        raise HTTPException(422, "Use a resume with 1 to 200 evidence lines and at most 40,000 characters.")
    if body.mode == "Custom" and (
        not body.sections or set(body.sections) - {f["section"] for f in facts.values()}
    ):
        raise HTTPException(422, "Select at least one available section.")
    try:
        from apps.api.app.budget import account

        with account(owner):
            result = rewrite.generate(config, body.mode, body.sections, facts, pack, jd, base)
    except SpendingLimitError as exc:
        raise HTTPException(429, public_provider_message(exc)) from None
    except Exception:
        raise HTTPException(
            502, "Generation or verification did not finish. No version was approved. Retry later."
        ) from None
    with session_scope() as session:
        run = live_application(session, current, run_id, lock=True)
        history = ledger.history(run)
        if len(history) != body.version:
            raise HTTPException(409, "A newer version exists. Reopen this application.")
        result["saved"] = datetime.now(timezone.utc).isoformat()
        result["confirmed_prompts"] = body.confirmed_prompts
        result["handled_prompts"] = list(dict.fromkeys(body.handled_prompts))
        result["follow_ups"] = [redact_personal_details(x) for x in body.answers]
        ledger.record(session, run, len(history) + 1, result)
        return result


def verified(run, version):
    history = ledger.history(run)
    if version < 1 or version > len(history):
        raise HTTPException(404, "Version unavailable.")
    entry = history[version - 1]
    if (
        not entry.get("claims")
        or entry["state"] not in {"Awaiting approval", "Approved"}
        or len(entry["claims"]) != len(entry["facts"])
        or {c["target"] for c in entry["claims"]} != set(entry["facts"])
        or entry["report"]["unsupported"]
        or entry["report"]["numerical"]
        or any(c["issues"] for c in entry["claims"])
    ):
        raise HTTPException(409, "Resolve flagged claims and verify a new version first.")
    return entry


@applications.post("/{run_id}/versions/{version}/approve")
def approve(run_id: str, version: int, current: CurrentUser = Depends(get_current_user)):
    with session_scope() as session:
        run = live_application(session, current, run_id, lock=True)
        entry = verified(run, version)
        row = ledger.row_for(session, run, version)
        scope = ledger.scope(ledger.claims, run) & (ledger.claims.c.version_id == row["id"])
        if session.scalar(select(ledger.claims.c.id).where(scope, ledger.claims.c.decision == "rejected")):
            raise HTTPException(409, "Resolve rejected suggestions before approval.")
        if entry["state"] != "Approved":
            session.execute(ledger.claims.update().where(scope).values(decision="accepted"))
            ledger.update_entry(
                session,
                run,
                version,
                {**entry, "state": "Approved", "approved_at": datetime.now(timezone.utc).isoformat()},
            )
        return {"state": "Approved"}


@applications.get("/{run_id}/versions/{version}/export")
def export(run_id: str, version: int, current: CurrentUser = Depends(get_current_user)):
    with session_scope() as session:
        run = live_application(session, current, run_id)
        entry = verified(run, version)
        if entry["state"] != "Approved":
            raise HTTPException(409, "Approve the verified version before export.")
        builder.render(builder.resume(entry, builder.Layout()), builder.Layout(), "txt")
        eid = ledger.log_export(session, run, version, "txt", {}, entry["text"].encode())
        return PlainTextResponse(
            entry["text"],
            headers={
                "X-Export-Id": eid,
                "Cache-Control": "private, no-store",
                "Content-Disposition": f'attachment; filename="resume-v{version}.txt"',
            },
        )


@applications.post("/{run_id}/versions/{version}/build/{fmt}")
def build_resume(
    run_id: str,
    version: int,
    fmt: str,
    layout: builder.Layout,
    current: CurrentUser = Depends(get_current_user),
):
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
    with session_scope() as session:
        run = live_application(session, current, run_id)
        headers["X-Export-Id"] = ledger.log_export(session, run, version, fmt, layout.model_dump(), data)
    headers["Content-Disposition"] = f'attachment; filename="resume-v{version}.{fmt}"'
    return Response(data, media_type=builder.TYPES[fmt], headers=headers)


@applications.put("/{run_id}/versions/{version}/layout")
def save_layout(
    run_id: str, version: int, layout: builder.Layout, current: CurrentUser = Depends(get_current_user)
):
    with session_scope() as session:
        run = live_application(session, current, run_id, lock=True)
        entry = verified(run, version)
        if entry["state"] != "Approved":
            raise HTTPException(409, "Approve the version before saving its layout.")
        builder.resume(entry, layout)
        ledger.update_entry(
            session, run, version, {**entry, "layout": layout.model_dump(exclude={"contact_space"})}
        )
        return {"saved": True}
