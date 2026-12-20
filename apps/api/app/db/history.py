"""Immutable version bodies and owner-scoped child rows."""
from hashlib import sha256

from sqlalchemy import select, text, insert
from sqlalchemy.orm import object_session

from apps.api.app.db.models import HISTORY_TABLES, new_id, utc_now

research, versions, evidence, claims, links, exports, submissions, answers = HISTORY_TABLES


def scope(table, run):
    return (table.c.user_id == run.user_id) & (table.c.run_id == run.id)


def values(run, **fields):
    return dict(id=new_id(), user_id=run.user_id, run_id=run.id, **fields)


def freeze(entry):
    from apps.api.app.services.resume_builder import structure
    data = dict(entry)
    body = data.pop("text")
    if "document" not in data:
        data["document"] = structure(body)
    if "".join(s["content"] for s in data["document"]["sections"]) != body:
        raise ValueError("Version document mismatch")
    return data


def thaw(data):
    return {**data, "text": "".join(s["content"] for s in data["document"]["sections"])}


def record(session, run, number, entry):
    row = values(run, number=number, payload=freeze(entry))
    session.execute(insert(versions), row)
    facts = {code: values(run, version_id=row["id"], code=code, body=f["text"])
             for code, f in entry.get("facts", {}).items()}
    if not number:
        from apps.api.app.services.rewrite import inventory
        facts = {code: values(run, version_id=row["id"], code=code, body=f["text"])
                 for code, f in inventory(entry["text"], []).items()}
    if facts:
        session.execute(insert(evidence), list(facts.values()))
    items, citations = [], []
    for claim in entry.get("claims", []):
        item = values(run, version_id=row["id"], target=claim["target"], body=claim["text"],
                      decision="accepted" if entry["state"] == "Approved" else None)
        items.append(item)
        for code in dict.fromkeys(claim["citations"]):
            if code in facts:
                citations.append(values(run, claim_id=item["id"], evidence_id=facts[code]["id"]))
    if items:
        session.execute(insert(claims), items)
    if citations:
        session.execute(insert(links), citations)
    return row["id"]


def initialize(session, run):
    pack = (run.result_json or {}).get("role_pack")
    if pack:
        session.execute(insert(research), values(run, job_id=run.job_id, snapshot=pack))
    record(session, run, 0, dict(state="Original", text=run.resume.redacted_text,
                                 saved=run.created_at.isoformat()))
    for number, entry in enumerate(run.application_versions or [], 1):
        record(session, run, number, entry)
    run.application_versions = None


def history(run):
    statement = select(versions.c.payload).where(scope(versions, run), versions.c.number > 0)
    return [thaw(data) for data in object_session(run).scalars(statement.order_by(versions.c.number))]


def row_for(session, run, number):
    from fastapi import HTTPException
    row = session.execute(select(versions).where(scope(versions, run), versions.c.number == number)).mappings().first()
    if row is None:
        raise HTTPException(404, "Version unavailable.")
    return row


def update_entry(session, run, number, entry):
    session.execute(versions.update().where(scope(versions, run), versions.c.number == number)
                    .values(payload=freeze(entry)))


def log_export(session, run, number, fmt, layout, data):
    vid = row_for(session, run, number)["id"]
    row = values(run, version_id=vid, format=fmt, layout=layout, digest=sha256(data).hexdigest(),
                 created_at=utc_now())
    session.execute(insert(exports), row)
    return row["id"]


def search(session, run, version_id, query):
    statement = select(evidence.c.code, evidence.c.body).where(scope(evidence, run),
                                                              evidence.c.version_id == version_id)
    if session.get_bind().dialect.name == "postgresql":
        statement = statement.where(text("to_tsvector('simple', body) @@ plainto_tsquery('simple', :q)")
                                    .bindparams(q=query))
    else:
        for word in query.split():
            statement = statement.where(evidence.c.body.icontains(word, autoescape=True))
    return [dict(r) for r in session.execute(statement.order_by(evidence.c.code).limit(20)).mappings()]


def remove(session, run):
    for table in reversed(HISTORY_TABLES):
        session.execute(table.delete().where(scope(table, run)))
