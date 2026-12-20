import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import Field
from sqlalchemy import select

from apps.api.app.application_common import live_application
from apps.api.app.auth import CurrentUser, get_current_user
from apps.api.app.db import history as ledger
from apps.api.app.db.database import session_scope
from apps.api.app.services import rewrite
from source.services.privacy_storage import decrypt_retained_text, encrypt_retained_text

applications = APIRouter()


class Journal(rewrite.Strict):
    kind: Literal["answers", "interview"]
    text: str = Field(min_length=1, max_length=40000)


@applications.post("/{run_id}/versions/{version}/journal")
def save_journal(run_id: str, version: int, body: Journal, current: CurrentUser = Depends(get_current_user)):
    with session_scope() as session:
        run = live_application(session, current, run_id)
        vid = ledger.row_for(session, run, version)["id"]
        if not body.text.strip():
            raise HTTPException(422, "Enter text to save.")
        try:
            ciphertext, nonce = encrypt_retained_text(
                json.dumps([run.user_id, run.id, vid, body.kind, body.text])
            )
        except ValueError:
            raise HTTPException(503, "Encrypted storage is unavailable.") from None
        item = ledger.values(
            run,
            job_id=run.job_id,
            version_id=vid,
            kind=body.kind,
            ciphertext=ciphertext,
            nonce=nonce,
            created_at=ledger.utc_now(),
        )
        session.execute(ledger.answers.insert(), item)
        return {"id": item["id"]}


@applications.get("/{run_id}/journal/{item_id}")
def read_journal(
    run_id: str, item_id: str, response: Response, current: CurrentUser = Depends(get_current_user)
):
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope() as session:
        run = live_application(session, current, run_id)
        a = ledger.answers
        item = session.execute(select(a).where(ledger.scope(a, run), a.c.id == item_id)).mappings().first()
        if not item:
            raise HTTPException(404, "Entry unavailable.")
        from cryptography.exceptions import InvalidTag

        try:
            data = json.loads(decrypt_retained_text(item["ciphertext"], item["nonce"]))
            if data[:-1] != [run.user_id, run.id, item["version_id"], item["kind"]]:
                raise ValueError()
        except (ValueError, InvalidTag):
            raise HTTPException(503, "Cannot decrypt this entry.") from None
        return {"text": data[-1]}


@applications.delete("/{run_id}/journal/{item_id}")
def erase_journal(run_id: str, item_id: str, current: CurrentUser = Depends(get_current_user)):
    with session_scope() as session:
        run = live_application(session, current, run_id)
        a = ledger.answers
        if not session.execute(a.delete().where(ledger.scope(a, run), a.c.id == item_id)).rowcount:
            raise HTTPException(404, "Entry unavailable.")
        return {"deleted": True}
