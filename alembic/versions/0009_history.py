"""Move per-application snapshots to owner-scoped version records."""

from alembic import op
import sqlalchemy as sa
import re
from uuid import uuid4
from types import SimpleNamespace

revision = "0009_history"
down_revision = "0008_applications"
branch_labels = None
depends_on = None

# Frozen schema and text parsing rules for the 0008 backfill.
ALIASES = {
    "summary": "Professional Summary",
    "professional summary": "Professional Summary",
    "profile": "Professional Summary",
    "objective": "Professional Summary",
    "technical skills": "Technical Skills",
    "skills": "Technical Skills",
    "technologies": "Technical Skills",
    "tools and technologies": "Technical Skills",
    "experience": "Work Experience",
    "work experience": "Work Experience",
    "employment": "Work Experience",
    "professional experience": "Work Experience",
    "employment history": "Work Experience",
    "projects": "Relevant Projects",
    "relevant projects": "Relevant Projects",
    "personal projects": "Relevant Projects",
    "academic projects": "Relevant Projects",
    "education": "Education",
    "qualifications": "Education",
    "certifications": "Certifications",
    "certificates": "Certifications",
    "achievements": "Achievements",
    "awards": "Achievements",
}


def define(metadata):
    def table(name, *columns):
        return sa.Table(
            name,
            metadata,
            sa.Column("id", sa.String(32), primary_key=True),
            sa.Column("user_id", sa.ForeignKey("users.id"), nullable=False, index=True),
            sa.Column(
                "run_id", sa.ForeignKey("analysis_runs.id", ondelete="CASCADE"), nullable=False, index=True
            ),
            *columns,
        )

    def ref(name, target):
        return sa.Column(name, sa.ForeignKey(target + ".id", ondelete="CASCADE"), nullable=False, index=True)

    def version():
        return ref("version_id", "resume_versions")

    def timestamp():
        return sa.Column("created_at", sa.DateTime(timezone=True), nullable=False)

    research = table(
        "job_research",
        ref("job_id", "jobs"),
        sa.Column("snapshot", sa.JSON, nullable=False),
        sa.UniqueConstraint("run_id"),
    )
    versions = table(
        "resume_versions",
        sa.Column("number", sa.Integer, nullable=False),
        sa.Column("payload", sa.JSON, nullable=False),
        sa.UniqueConstraint("run_id", "number"),
    )
    facts = table(
        "version_evidence",
        version(),
        sa.Column("code", sa.String(32), nullable=False),
        sa.Column("body", sa.Text, nullable=False),
        sa.UniqueConstraint("version_id", "code"),
    )
    claims = table(
        "claims",
        version(),
        sa.Column("target", sa.String(32), nullable=False),
        sa.Column("body", sa.Text, nullable=False),
        sa.Column("decision", sa.String(12)),
        sa.UniqueConstraint("version_id", "target"),
    )
    links = table(
        "claim_evidence",
        ref("claim_id", "claims"),
        ref("evidence_id", "version_evidence"),
        sa.UniqueConstraint("claim_id", "evidence_id"),
    )
    exports = table(
        "resume_exports",
        version(),
        sa.Column("format", sa.String(8), nullable=False),
        sa.Column("layout", sa.JSON, nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("file_digest", sa.String(64)),
        timestamp(),
    )
    submissions = table(
        "resume_submissions",
        version(),
        sa.Column("export_id", sa.ForeignKey("resume_exports.id", ondelete="CASCADE")),
        sa.Column("digest", sa.String(64)),
        timestamp(),
        sa.UniqueConstraint("version_id", "digest"),
    )
    answers = table(
        "application_answers",
        ref("job_id", "jobs"),
        version(),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("ciphertext", sa.Text, nullable=False),
        sa.Column("nonce", sa.String(64), nullable=False),
        timestamp(),
    )
    return research, versions, facts, claims, links, exports, submissions, answers


def inventory(base, answers):
    section = "Overview"
    rows = []
    for raw in base.splitlines():
        line = raw.strip()
        heading = ALIASES.get(line.lower().rstrip(":"))
        if heading:
            section = heading
        elif line and not re.fullmatch(r"\[REDACTED[^]]*\]", line):
            rows.append(dict(section=section, text=line, source="resume"))
    for answer in dict.fromkeys(answers):
        if answer.strip():
            rows.append(dict(section="Additional contributions", text=answer.strip(), source="confirmed"))
    return {f"E{i:03}": row for i, row in enumerate(rows, 1)}


def structure(text):
    sections = []
    for line in text.splitlines(keepends=True):
        title = line.strip().rstrip(":").casefold()
        if title in ALIASES or title == "additional contributions":
            sections.append(dict(id=len(sections), title=line.strip(), content=line))
        else:
            if not sections:
                sections.append(dict(id=0, title="", content=""))
            sections[-1]["content"] += line
    return {"sections": sections}


def values(run, **fields):
    return dict(id=new_id(), user_id=run.user_id, run_id=run.id, **fields)


def freeze(entry):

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
    versions, evidence, claims, links = run.tables[1:5]
    row = values(run, number=number, payload=freeze(entry))
    session.execute(sa.insert(versions), row)
    facts = {
        code: values(run, version_id=row["id"], code=code, body=f["text"])
        for code, f in entry.get("facts", {}).items()
    }
    if not number:
        facts = {
            code: values(run, version_id=row["id"], code=code, body=f["text"])
            for code, f in inventory(entry["text"], []).items()
        }
    if facts:
        session.execute(sa.insert(evidence), list(facts.values()))
    items, citations = [], []
    for claim in entry.get("claims", []):
        item = values(
            run,
            version_id=row["id"],
            target=claim["target"],
            body=claim["text"],
            decision="accepted" if entry["state"] == "Approved" else None,
        )
        items.append(item)
        for code in dict.fromkeys(claim["citations"]):
            if code in facts:
                citations.append(values(run, claim_id=item["id"], evidence_id=facts[code]["id"]))
    if items:
        session.execute(sa.insert(claims), items)
    if citations:
        session.execute(sa.insert(links), citations)
    return row["id"]


def initialize(session, run):
    research = run.tables[0]
    pack = (run.result_json or {}).get("role_pack")
    if pack:
        session.execute(sa.insert(research), values(run, job_id=run.job_id, snapshot=pack))
    record(
        session,
        run,
        0,
        dict(state="Original", text=run.resume.redacted_text, saved=run.created_at.isoformat()),
    )
    for number, entry in enumerate(run.application_versions or [], 1):
        record(session, run, number, entry)
    run.application_versions = None


def new_id():
    return uuid4().hex


def schema(connection):
    metadata = sa.MetaData()
    metadata.reflect(connection, only=["users", "analysis_runs", "jobs", "resumes"], resolve_fks=False)
    return metadata.tables["analysis_runs"], metadata.tables["resumes"], define(metadata)


def upgrade():
    connection = op.get_bind()
    runs, resumes, tables = schema(connection)
    for table in tables:
        table.create(connection)
    if connection.dialect.name == "postgresql":
        op.execute(
            "CREATE INDEX ix_version_evidence_fts ON version_evidence USING gin (to_tsvector('simple', body))"
        )
        for table in tables:
            op.execute(f"ALTER TABLE {table.name} ENABLE ROW LEVEL SECURITY")
    query = (
        sa.select(runs, resumes.c.redacted_text)
        .join(resumes, runs.c.resume_id == resumes.c.id)
        .where(runs.c.posting_key.is_not(None), runs.c.status == "completed")
    )
    for row in connection.execute(query).mappings():
        run = SimpleNamespace(
            **row, tables=tables, resume=SimpleNamespace(redacted_text=row["redacted_text"])
        )
        initialize(connection, run)
        connection.execute(runs.update().where(runs.c.id == run.id).values(application_versions=sa.null()))


def downgrade():
    connection = op.get_bind()
    runs, _, tables = schema(connection)
    v = tables[1]
    for rid in connection.scalars(sa.select(v.c.run_id).distinct()):
        items = [
            thaw(payload)
            for payload in connection.scalars(
                sa.select(v.c.payload).where(v.c.run_id == rid, v.c.number > 0).order_by(v.c.number)
            )
        ]
        connection.execute(runs.update().where(runs.c.id == rid).values(application_versions=items))
    for table in reversed(tables):
        table.drop(connection)
