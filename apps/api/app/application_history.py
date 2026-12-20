from datetime import datetime, timezone
from difflib import unified_diff
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import Field
from sqlalchemy import select

from apps.api.app.application_common import live_application
from apps.api.app.auth import CurrentUser, get_current_user
from apps.api.app.db import history as ledger
from apps.api.app.db.database import session_scope
from apps.api.app.services import rewrite

applications = APIRouter()


def utc_stamp(value):
    # SQLite returns UTC without the offset. Older JSON snapshots may do the same.
    stamp = datetime.fromisoformat(value) if isinstance(value, str) else value
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=timezone.utc)
    return stamp.astimezone(timezone.utc).isoformat()


class VersionLabel(rewrite.Strict):
    label: str = Field(max_length=80)


@applications.put("/{run_id}/versions/{version}/label")
def label_version(
    run_id: str, version: int, body: VersionLabel, current: CurrentUser = Depends(get_current_user)
):
    with session_scope() as session:
        run = live_application(session, current, run_id, lock=True)
        row = ledger.row_for(session, run, version)
        table = ledger.versions
        session.execute(
            table.update()
            .where(table.c.id == row["id"])
            .values(payload={**row["payload"], "label": body.label.strip()})
        )
        return {"saved": True}


class Decision(rewrite.Strict):
    target: str = Field(max_length=32)
    decision: Literal["accepted", "rejected"]


class Restore(rewrite.Strict):
    latest: int = Field(ge=0)


@applications.get("/{run_id}/history")
def timeline(run_id: str, response: Response, current: CurrentUser = Depends(get_current_user)):
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope() as session:
        run = live_application(session, current, run_id)

        def rows(table, *columns):
            items = [
                dict(r) for r in session.execute(select(*columns).where(ledger.scope(table, run))).mappings()
            ]
            for item in items:
                if item.get("created_at"):
                    item["created_at"] = utc_stamp(item["created_at"])
            return items

        v, c, e, s, a = ledger.versions, ledger.claims, ledger.exports, ledger.submissions, ledger.answers
        versions_list = []
        for row in sorted(rows(v, v.c.id, v.c.number, v.c.payload), key=lambda item: item["number"]):
            data = row["payload"]
            proposals = [
                dict(target=x["target"], proposed=x["text"], original=data["facts"][x["target"]]["text"])
                for x in data.get("claims", [])
                if x["text"] != data["facts"][x["target"]]["text"]
            ]
            versions_list.append(
                dict(
                    id=row["id"],
                    number=row["number"],
                    saved=utc_stamp(data["saved"]),
                    state=data["state"],
                    label=data.get("label", ""),
                    restored=data.get("restored"),
                    proposals=proposals,
                )
            )
        return dict(
            versions=versions_list,
            score=run.overall_score,
            decisions=rows(c, c.c.version_id, c.c.target, c.c.decision),
            exports=rows(e, e.c.version_id, e.c.id, e.c.format, e.c.created_at, e.c.file_digest),
            submissions=rows(s, s.c.version_id, s.c.export_id, s.c.created_at, s.c.digest),
            journal=rows(a, a.c.version_id, a.c.id, a.c.kind, a.c.created_at),
        )


@applications.get("/{run_id}/versions/{version}/compare")
def compare_versions(
    run_id: str,
    version: int,
    other: int,
    response: Response,
    current: CurrentUser = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope() as session:
        run = live_application(session, current, run_id)

        def lines(n):
            return ledger.thaw(ledger.row_for(session, run, n)["payload"])["text"].splitlines()

        return {
            "diff": list(
                unified_diff(
                    lines(other), lines(version), fromfile=str(other), tofile=str(version), lineterm=""
                )
            )
        }


@applications.post("/{run_id}/versions/{version}/restore")
def restore(run_id: str, version: int, body: Restore, current: CurrentUser = Depends(get_current_user)):
    with session_scope() as session:
        run = live_application(session, current, run_id, lock=True)
        if len(ledger.history(run)) != body.latest:
            raise HTTPException(409, "Refresh version history before restoring.")
        source = ledger.row_for(session, run, version)["payload"]
        entry = dict(
            text=ledger.thaw(source)["text"],
            state="Draft",
            restored=version,
            saved=datetime.now(timezone.utc).isoformat(),
        )
        if source["state"] == "Approved":
            entry = {**source, **entry, "state": "Awaiting approval"}
            entry.pop("approved_at", None)
        entry.pop("label", None)
        ledger.record(session, run, body.latest + 1, entry)
        return {"version": body.latest + 1}


@applications.put("/{run_id}/versions/{version}/decision")
def decide(run_id: str, version: int, body: Decision, current: CurrentUser = Depends(get_current_user)):
    with session_scope() as session:
        run = live_application(session, current, run_id, lock=True)
        row = ledger.row_for(session, run, version)
        data = row["payload"]
        if data["state"] != "Awaiting approval":
            raise HTTPException(409, "Only pending verified suggestions can be reviewed.")
        if not any(
            c["target"] == body.target and c["text"] != data["facts"][c["target"]]["text"]
            for c in data["claims"]
        ):
            raise HTTPException(404, "Unknown suggestion.")
        c = ledger.claims
        changed = session.execute(
            c.update()
            .where(ledger.scope(c, run), c.c.version_id == row["id"], c.c.target == body.target)
            .values(decision=body.decision)
        )
        if not changed.rowcount:
            raise HTTPException(404, "Unknown suggestion.")
        return {"saved": True}


class Search(rewrite.Strict):
    q: str = Field(min_length=1, max_length=100)


@applications.post("/{run_id}/versions/{version}/evidence")
def search_evidence(
    run_id: str,
    version: int,
    body: Search,
    response: Response,
    current: CurrentUser = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "private, no-store"
    q = body.q
    if not 1 <= len(q.strip()) <= 100:
        raise HTTPException(422, "Enter a short search term.")
    with session_scope() as session:
        run = live_application(session, current, run_id)
        return ledger.search(session, run, ledger.row_for(session, run, version)["id"], q)
