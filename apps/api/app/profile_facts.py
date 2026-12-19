"""Private, encrypted profile facts. Never expose the ledger in master responses."""
from datetime import datetime, timezone
import json
import re
from typing import Literal
from uuid import uuid4

import requests
from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import update

from apps.api.app.auth import CurrentUser, get_current_user
from apps.api.app.db.database import session_scope
from apps.api.app.db.models import MasterResume
from apps.api.app.db.repositories import get_or_create_user
from apps.api.app.services.parse_service import parse_resume
from apps.api.app.services.posting import application_key
from source.services.privacy_storage import decrypt_retained_text, encrypt_retained_text

router = APIRouter(prefix="/profile", tags=["profile"])
Category = Literal["professional experience", "technical skills", "projects", "certifications",
                   "education", "achievements", "performance metrics", "leadership and collaboration",
                   "business outcomes", "tools and technologies"]
HEADINGS = {name: name for name in Category.__args__}
HEADINGS.update({"skills": "technical skills", "experience": "professional experience",
                 "work experience": "professional experience", "personal projects": "projects",
                 "certificates": "certifications", "tools": "tools and technologies"})


class Note(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=3000)
    category: Category
    association: str = Field(default="", max_length=250)
    source: Literal["manual", "chat"] = "manual"
    confirmed: bool = False


def fact(text, category, source, reference, association="", status="needs_confirmation"):
    return dict(id=uuid4().hex, text=text, category=category, source=source,
                reference=reference, association=association, status=status,
                modified_at=datetime.now(timezone.utc).isoformat())


def extract(text, filename):
    # Preserve source wording. Skip contact headers and unrecognized sections.
    section = context = ""
    items = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        heading = line.casefold().rstrip(":")
        if heading in HEADINGS or heading in {"summary", "professional summary", "references", "interests", "languages"}:
            section, context = HEADINGS.get(heading, ""), ""
            continue
        if not line or not section or "@" in line:
            continue
        bullet = line.startswith(("-", "*", "\u2022"))
        if raw[:1].isspace() and not bullet and items and items[-1]["category"] == section:
            items[-1]["text"] += " " + line
            continue
        if section in ("projects", "professional experience") and not bullet:
            context = line
        items.append(fact(line, section, "resume", f"{filename}#L{number}", context, "source_backed"))
    return items


def unpack(row):
    data = json.loads(decrypt_retained_text(row.ciphertext, row.nonce))
    if "resume" not in data:
        return {"resume": data, "facts": extract(data["text"], data["filename"])}
    return data


def unique(items):
    seen = set()
    for item in items:
        key = (item["source"], item["association"].casefold(), " ".join(item["text"].casefold().split()))
        if key not in seen:
            seen.add(key)
            yield item


def encode(resume, items):
    return encrypt_retained_text(json.dumps({"resume": resume, "facts": list(unique(items))}))


def active(row):
    return row is not None and row.expires_at.replace(tzinfo=timezone.utc) > datetime.now(timezone.utc)


def mutate(current, operation, expected_resume=None, origin=None):
    with session_scope() as session:
        owner = get_or_create_user(session, current.subject, current.email)
        row = session.get(MasterResume, owner.id)
        if not active(row):
            raise HTTPException(409, "Save an encrypted master resume first.")
        data = unpack(row)
        if expected_resume is not None and data["resume"]["text"].strip() != expected_resume.strip():
            raise HTTPException(409, "Master resume changed. Refresh before confirming.")
        result = operation(data["facts"])
        if origin is not None:
            item = find(data["facts"], result["id"])
            link = dict(posting_key=application_key(owner.id, origin), requirement=origin.requirement,
                        prompt=origin.prompt, company=origin.company, role=origin.job_title)
            origins = item.setdefault("origins", [])
            if link not in origins:
                origins.append(link)
        ciphertext, nonce = encode(data["resume"], data["facts"])
        changed = session.execute(update(MasterResume).where(
            MasterResume.user_id == owner.id, MasterResume.nonce == row.nonce
        ).values(ciphertext=ciphertext, nonce=nonce))
        if not changed.rowcount:
            raise HTTPException(409, "Profile changed. Retry your update.")
        return result


def add(current, item, expected_resume=None, origin=None):
    def append(items):
        for existing in items:
            if len(list(unique([existing, item]))) == 1:
                if expected_resume is not None and existing["text"] == item["text"]:
                    existing.update(status="user_confirmed", modified_at=datetime.now(timezone.utc).isoformat())
                elif expected_resume is not None:
                    raise HTTPException(409, "Similar note already exists. Review your saved details.")
                return {"id": existing["id"], "status": existing["status"]}
        if len(items) >= 2000:
            raise HTTPException(409, "Profile limit reached.")
        items.append(item)
        return {"id": item["id"], "status": item["status"]}
    return mutate(current, append, expected_resume, origin)


@router.post("/notes")
def note(body: Note, current: CurrentUser = Depends(get_current_user)):
    status = "user_confirmed" if body.confirmed else ("unsupported" if body.source == "manual" else "needs_confirmation")
    return add(current, fact(body.text, body.category, body.source, body.source, body.association, status))


@router.post("/github")
def github(repository: str, current: CurrentUser = Depends(get_current_user)):
    if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9_][A-Za-z0-9_.-]*", repository):
        raise HTTPException(422, "Use owner/repository.")
    try:
        response = requests.get(f"https://api.github.com/repos/{repository}", timeout=6, allow_redirects=False)
        if response.status_code != 200:
            raise HTTPException(422, "Public repository unavailable.")
        description = response.json().get("description")
    except (requests.RequestException, ValueError):
        raise HTTPException(502, "GitHub unavailable.") from None
    if not description:
        raise HTTPException(422, "Repository has no description.")
    return add(current, fact(description, "projects", "github", f"https://github.com/{repository}", repository))


@router.post("/certificate")
async def certificate(file: UploadFile, current: CurrentUser = Depends(get_current_user)):
    parsed = await parse_resume(file, uuid4().hex)
    if not parsed.text.strip() or len(parsed.text) > 6000:
        raise HTTPException(422, "Provide a short, readable certificate.")
    return add(current, fact(parsed.text, "certifications", "certificate", parsed.filename))


def find(items, item_id):
    for item in items:
        if item["id"] == item_id:
            return item
    raise HTTPException(404, "Profile note not found.")


@router.patch("/notes/{item_id}")
def edit_note(item_id: str, body: Note, current: CurrentUser = Depends(get_current_user)):
    def change(items):
        item = find(items, item_id)
        updated = fact(body.text, body.category, "manual", "edited", body.association,
                       "user_confirmed" if body.confirmed else "needs_confirmation")
        if any(other is not item and len(list(unique([other, updated]))) == 1 for other in items):
            raise HTTPException(409, "Duplicate note.")
        item.setdefault("original_source", [item["source"], item["reference"]])
        item.update(updated, id=item_id)
        return {"status": item["status"]}
    return mutate(current, change)


@router.post("/notes/{item_id}/approve")
def approve(item_id: str, current: CurrentUser = Depends(get_current_user)):
    def confirm(items):
        item = find(items, item_id)
        item.update(status="user_confirmed", modified_at=datetime.now(timezone.utc).isoformat())
        return {"status": item["status"]}
    return mutate(current, confirm)


@router.delete("/notes/{item_id}")
def remove(item_id: str, current: CurrentUser = Depends(get_current_user)):
    def discard(items):
        items.remove(find(items, item_id))
        return {"removed": True}
    return mutate(current, discard)

@router.get("/contributions")
def contributions(response: Response, current: CurrentUser = Depends(get_current_user)):
    """Only user-submitted additions, never the extracted resume ledger."""
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope() as session:
        owner = get_or_create_user(session, current.subject, current.email)
        row = session.get(MasterResume, owner.id)
        if not active(row):
            return []
        return [dict(id=item["id"], text=item["text"], category=item["category"],
                     association=item["association"], **({"origins": item["origins"]} if item.get("origins") else {}),
                     confirmed=item["status"] == "user_confirmed")
                for item in unpack(row)["facts"] if item["source"] != "resume"]


def confirmed_items(current, resume_text):
    """Only explicitly confirmed additions for this exact master can leave the profile."""
    with session_scope() as session:
        owner = get_or_create_user(session, current.subject, current.email)
        row = session.get(MasterResume, owner.id)
        if not active(row):
            return []
        data = unpack(row)
        if data["resume"]["text"] != resume_text:
            return []
        return [item for item in data["facts"]
                if item["status"] == "user_confirmed" and item["source"] != "resume"]


def confirmed_context(current, resume_text):
    return "\n".join(item["text"] for item in confirmed_items(current, resume_text))


class InterviewNote(BaseModel):
    job_description: str = Field(min_length=1, max_length=100000)
    requirement: str = Field(min_length=1, max_length=350)
    prompt: str = Field(min_length=1, max_length=1000)
    company: str = Field(default="", max_length=500)
    job_title: str = Field(default="", max_length=500)
    job_link: str = Field(default="", max_length=4096)
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    text: str = Field(min_length=1, max_length=3000)
    category: Category
    resume_text: str = Field(min_length=1, max_length=200000)


@router.post("/interview")
def confirm_interview(body: InterviewNote, current: CurrentUser = Depends(get_current_user)):
    from apps.api.app.interview import questions
    if not any(q["requirement"] == body.requirement and q["prompt"] == body.prompt
               and q["category"] == body.category for q in questions(body.job_description, body.resume_text)):
        raise HTTPException(422, "Refresh this interview before confirming.")
    item = fact(body.text, body.category, "chat", "requirement interview", status="user_confirmed")
    return add(current, item, expected_resume=body.resume_text, origin=body)


def selected_notes(current, resume, ids):
    if not ids:
        return []
    with session_scope() as session:
        owner = get_or_create_user(session, current.subject, current.email)
        row = session.get(MasterResume, owner.id)
        if active(row):
            data = unpack(row)
            if data["resume"]["text"].strip() == resume.strip():
                eligible = {item["id"]: item["text"] for item in data["facts"]
                            if item["source"] != "resume" and item["status"] == "user_confirmed"}
                if all(key in eligible for key in ids):
                    return [eligible[key] for key in dict.fromkeys(ids)]
    raise HTTPException(409, "A selected answer changed or expired. Review your profile before continuing.")
