from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field
from sqlalchemy import select

from apps.api.app.application_common import live_application
from apps.api.app.auth import CurrentUser, get_current_user
from apps.api.app.db import history as ledger
from apps.api.app.db import repositories
from apps.api.app.db.database import session_scope
from apps.api.app.services import rewrite

applications = APIRouter()


class Submission(rewrite.Strict):
    export_id: str | None = Field(default=None, max_length=32)
    digest: str | None = Field(default=None, pattern="^[a-f0-9]{64}$")


class Download(rewrite.Strict):
    digest: str = Field(pattern="^[a-f0-9]{64}$")


@applications.put("/{run_id}/versions/{version}/downloads/{export_id}")
def downloaded(
    run_id: str,
    version: int,
    export_id: str,
    body: Download,
    current: CurrentUser = Depends(get_current_user),
):
    with session_scope() as session:
        run = live_application(session, current, run_id)
        vid = ledger.row_for(session, run, version)["id"]
        e = ledger.exports
        changed = session.execute(
            e.update()
            .where(
                ledger.scope(e, run), e.c.id == export_id, e.c.version_id == vid, e.c.file_digest.is_(None)
            )
            .values(file_digest=body.digest)
        )
        if not changed.rowcount:
            raise HTTPException(404, "Export unavailable.")
        return {"saved": True}


@applications.post("/{run_id}/versions/{version}/submit")
def associate(run_id: str, version: int, body: Submission, current: CurrentUser = Depends(get_current_user)):
    with session_scope() as session:
        run = live_application(session, current, run_id, lock=True)
        record = ledger.row_for(session, run, version)
        if version and record["payload"]["state"] != "Approved":
            raise HTTPException(409, "Select the original or an approved resume.")
        digest, fmt = body.digest, "original" if not version else "version"
        if not (digest or body.export_id):
            raise HTTPException(422, "Identify the submitted file.")
        if body.export_id:
            e = ledger.exports
            item = (
                session.execute(
                    select(e).where(
                        ledger.scope(e, run), e.c.version_id == record["id"], e.c.id == body.export_id
                    )
                )
                .mappings()
                .first()
            )
            if not item or not item["file_digest"]:
                raise HTTPException(404, "Downloaded file unavailable.")
            if digest and digest != item["file_digest"]:
                raise HTTPException(409, "File does not match this download.")
            digest, fmt = item["file_digest"], item["format"]
        # live_application holds the parent write lock until commit.
        table = ledger.submissions
        existing = session.scalar(
            select(table.c.id).where(
                ledger.scope(table, run), table.c.version_id == record["id"], table.c.digest == digest
            )
        )
        if existing:
            return {"version": version, "format": fmt}
        session.execute(
            ledger.submissions.insert(),
            ledger.values(
                run,
                version_id=record["id"],
                export_id=body.export_id,
                digest=digest,
                created_at=ledger.utc_now(),
            ),
        )
        result = dict(run.result_json or {})
        tracker = dict(result.get("tracker") or {})
        tracker.update(submitted_version=version, submitted_format=fmt)
        result["tracker"] = tracker
        run.result_json = result
        if tracker.get("status") in (None, "Not saved", "Saved", "Wishlist"):
            repositories.update_tracker_status(session, run, "Applied")
        return {"version": version, "format": fmt}
