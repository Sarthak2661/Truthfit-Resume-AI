"""Read-only career summaries and approved, extractive communication drafts."""

from collections import Counter, defaultdict
from datetime import date
from statistics import median

from fastapi import APIRouter, Depends, Response, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from apps.api.app.application_common import owned, live_application
from apps.api.app.application_rewrite import verified
from apps.api.app.auth import CurrentUser, get_current_user
from apps.api.app.budget import spending, limits
from apps.api.app.db import history
from apps.api.app.db.database import session_scope
from apps.api.app.db.models import AnalysisRun, usage, utc_now
from apps.api.app.db.repositories import get_or_create_user

career = APIRouter(prefix="/career")


def outcome(tracker):
    stages = dict(tracker.get("stages", {}))
    status = tracker.get("status")
    applied = tracker.get("applied_at") or stages.get("Applied")
    offered = bool(status == "Offer" or "Offer" in stages)
    interviewed = bool(status == "Interview" or "Interview" in stages)
    submitted = bool(
        applied
        or interviewed
        or offered
        or status in ("Applied", "Rejected")
        or "Rejected" in stages
        or tracker.get("submitted_version") is not None
    )
    delay = None
    try:
        first = min(
            date.fromisoformat(stages[k]) for k in ("Interview", "Offer", "Rejected") if stages.get(k)
        )
        days = (first - date.fromisoformat(applied)).days
        if days >= 0:
            delay = days
    except (ValueError, TypeError):
        pass
    return [1, int(submitted), int(interviewed), int(offered)], applied, delay


@career.get("")
def metrics(
    response: Response,
    start: date | None = None,
    end: date | None = None,
    current: CurrentUser = Depends(get_current_user),
):
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope() as session:
        owner = get_or_create_user(session, current.subject, current.email).id
        buckets = defaultdict(lambda: defaultdict(lambda: [0, 0, 0, 0]))
        gaps = Counter()
        delays = []
        query = (
            owned(session, current)
            .where(AnalysisRun.status == "completed")
            .options(selectinload(AnalysisRun.job), selectinload(AnalysisRun.skill_gaps))
        )
        from apps.api.app.application_common import posting_identity

        if start and end and start > end:
            raise HTTPException(422, "Start must precede end.")
        jobs = defaultdict(list)
        hits = savings = unpriced = missing_interview = analyses = 0
        for run in session.scalars(query.order_by(AnalysisRun.created_at.desc(), AnalysisRun.id.desc())):
            jobs[posting_identity(run)].append(run)
        for revisions in jobs.values():
            latest = revisions[0]
            trackers = [(r.result_json or {}).get("tracker", {}) for r in revisions]
            stages = [outcome(t) for t in trackers]
            index = next((i for i, s in enumerate(stages) if s[0][1]), 0)
            tracker = trackers[index]
            run = revisions[index]
            _, applied, delay = stages[index]
            try:
                cohort = date.fromisoformat(applied)
            except (TypeError, ValueError):
                cohort = latest.created_at.date()
            if (start and cohort < start) or (end and cohort > end):
                continue
            analyses += len(revisions)
            for revision in revisions:
                result = revision.result_json or {}
                n = result.get("cache_hits", 0)
                cost = result.get("analysis_metadata", {}).get("estimated_cost_micros")
                hits += n
                if cost is None:
                    unpriced += n
                else:
                    savings += n * cost
            counts = [max(s[0][i] for s in stages) for i in range(4)]
            missing_interview += int(counts[3] and not counts[2])
            if delay is not None:
                delays.append(delay)
            gaps.update({g.normalized_skill for g in latest.skill_gaps})
            groups = [("Overall", "Unique postings"), ("Role", run.job.title or "Unspecified")]
            version = tracker.get("submitted_version")
            if version is not None:
                groups.append(("Submitted revision", "Original" if version == 0 else f"v{version}"))
            for group, label in groups:
                row = buckets[group][label]
                for i, n in enumerate(stages[index][0] if group == "Submitted revision" else counts):
                    row[i] += n
            try:
                when = date.fromisoformat(applied)
                for key, fmt in [("Weekly applications", "%G-W%V"), ("Monthly applications", "%Y-%m")]:
                    buckets[key].setdefault(when.strftime(fmt), 0)
                    buckets[key][when.strftime(fmt)] += 1
            except (TypeError, ValueError):
                pass
        providers = defaultdict(lambda: [0, 0, 0, 0, 0])
        held = over = 0
        for row in session.execute(select(usage).where(usage.c.user_id == owner)).mappings():
            held += row["reserved"] if row["cost"] is None else 0
            over += max(0, (row["cost"] or 0) - row["maximum"])
            totals = providers[row["provider"] + " / " + row["model"]]
            for i, n in enumerate(
                [
                    1,
                    row["tokens"] or 0,
                    row["cost"] or 0,
                    int(row["cost"] is None),
                    int(row["tokens"] is None),
                ]
            ):
                totals[i] += n
        return dict(
            analyses=analyses,
            hits=hits,
            savings=savings,
            unpriced=unpriced,
            missingInterview=missing_interview,
            held=held,
            over=over,
            groups=buckets,
            gaps=gaps.most_common(10),
            providers=providers,
            delay=median(delays) if delays else None,
            samples=len(delays),
            spend=spending(session, owner, utc_now()),
            limits=limits(),
        )


@career.get("/{run_id}/prepare")
def prepare(run_id: str, response: Response, current: CurrentUser = Depends(get_current_user)):
    response.headers["Cache-Control"] = "private, no-store"
    with session_scope() as session:
        run = live_application(session, current, run_id)
        result = run.result_json or {}
        submitted = result.get("tracker", {}).get("submitted_version")
        number = submitted
        if number is None:
            number = next(
                (
                    i
                    for i, v in reversed(list(enumerate(history.history(run), 1)))
                    if v["state"] == "Approved"
                ),
                None,
            )
        if number is None:
            raise HTTPException(409, "Approve a resume or record a submission to start preparation.")
        pack = result.get("role_pack", {})
        if number:
            entry = verified(run, number)
            if entry["state"] != "Approved":
                raise HTTPException(409, "Approval required.")
            lines = [
                dict(text=c["text"], ids=c["citations"], section=c["section"])
                for c in entry["claims"]
                if c["text"] in entry["text"]
                and c["citations"]
                and all(k in entry["facts"] for k in c["citations"])
            ]
        else:
            # Original text supports questions, but has no approved rewrite verdict.
            lines = []
        base = history.row_for(session, run, number)["payload"]
        original = history.thaw(base)["text"]
        terms = [k for k in pack.get("keywords", []) if k.casefold() in original.casefold()]
        lines.sort(key=lambda line: sum(k.casefold() in line["text"].casefold() for k in terms), reverse=True)
        return dict(
            version=number,
            submitted=submitted is not None,
            lines=lines,
            terms=terms,
            role=run.job.title or "open position",
            company=run.job.company or "your organization",
        )
