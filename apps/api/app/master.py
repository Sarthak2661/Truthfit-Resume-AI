from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import delete

from apps.api.app.auth import CurrentUser, get_current_user
from apps.api.app.config import retention_days
from apps.api.app.db.database import session_scope
from apps.api.app.db.models import MasterResume
from apps.api.app.db.repositories import get_or_create_user
from apps.api.app.schemas import ResumeParseResponse
from apps.api.app.profile_facts import active, encode, extract, unpack, router

master_router = APIRouter()
master_router.include_router(router)


@master_router.put("/resumes/master")
def save_master(data: ResumeParseResponse, current: CurrentUser = Depends(get_current_user)):
    if not data.text.strip():
        raise HTTPException(422, "Resume text is required.")
    expires = datetime.now(timezone.utc) + timedelta(days=retention_days("completed"))
    with session_scope() as session:
        owner = get_or_create_user(session, current.subject, current.email)
        previous = session.get(MasterResume, owner.id, with_for_update=True)
        try:
            prior = unpack(previous) if active(previous) else None
            facts = prior["facts"] if prior else []
            if not prior or prior["resume"]["text"] != data.text or prior["resume"]["filename"] != data.filename:
                facts = [item for item in facts if item["source"] != "resume"]
                facts.extend(extract(data.text, data.filename))
            ciphertext, nonce = encode(data.model_dump(), facts)
        except ValueError:
            raise HTTPException(503, "Encrypted storage is unavailable. Use this session only.") from None
        session.merge(MasterResume(user_id=owner.id, ciphertext=ciphertext, nonce=nonce, expires_at=expires))
    return {"expires_at": expires}


@master_router.get("/resumes/master")
def read_master(response: Response, current: CurrentUser = Depends(get_current_user)):
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope() as session:
        owner = get_or_create_user(session, current.subject, current.email)
        row = session.get(MasterResume, owner.id)
        if not row:
            return None
        if row.expires_at.replace(tzinfo=timezone.utc) <= datetime.now(timezone.utc):
            session.delete(row)
            return None
        return {"resume": ResumeParseResponse.model_validate(unpack(row)["resume"]),
                "expires_at": row.expires_at.replace(tzinfo=timezone.utc)}


@master_router.delete("/resumes/master", status_code=204)
def remove_master(current: CurrentUser = Depends(get_current_user)):
    with session_scope() as session:
        owner = get_or_create_user(session, current.subject, current.email)
        session.execute(delete(MasterResume).where(MasterResume.user_id == owner.id))
