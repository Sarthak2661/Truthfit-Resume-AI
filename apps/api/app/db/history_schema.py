"""Version 0009 schema shared by Alembic and the disposable SQLite test database."""
import sqlalchemy as sa


def define(metadata):
    def table(name, *columns):
        return sa.Table(name, metadata,
                        sa.Column("id", sa.String(32), primary_key=True),
                        sa.Column("user_id", sa.ForeignKey("users.id"), nullable=False, index=True),
                        sa.Column("run_id", sa.ForeignKey("analysis_runs.id", ondelete="CASCADE"),
                                  nullable=False, index=True),
                        *columns)

    def ref(name, target):
        return sa.Column(name, sa.ForeignKey(target + ".id", ondelete="CASCADE"), nullable=False, index=True)

    def version():
        return ref("version_id", "resume_versions")

    def timestamp():
        return sa.Column("created_at", sa.DateTime(timezone=True), nullable=False)

    research = table("job_research", ref("job_id", "jobs"), sa.Column("snapshot", sa.JSON, nullable=False),
                     sa.UniqueConstraint("run_id"))
    versions = table("resume_versions", sa.Column("number", sa.Integer, nullable=False),
                     sa.Column("payload", sa.JSON, nullable=False), sa.UniqueConstraint("run_id", "number"))
    facts = table("version_evidence", version(), sa.Column("code", sa.String(32), nullable=False),
                  sa.Column("body", sa.Text, nullable=False), sa.UniqueConstraint("version_id", "code"))
    claims = table("claims", version(), sa.Column("target", sa.String(32), nullable=False),
                   sa.Column("body", sa.Text, nullable=False), sa.Column("decision", sa.String(12)),
                   sa.UniqueConstraint("version_id", "target"))
    links = table("claim_evidence", ref("claim_id", "claims"), ref("evidence_id", "version_evidence"),
                  sa.UniqueConstraint("claim_id", "evidence_id"))
    exports = table("resume_exports", version(), sa.Column("format", sa.String(8), nullable=False),
                    sa.Column("layout", sa.JSON, nullable=False), sa.Column("digest", sa.String(64), nullable=False),
                    sa.Column("file_digest", sa.String(64)),
                    timestamp())
    submissions = table("resume_submissions", version(),
                        sa.Column("export_id", sa.ForeignKey("resume_exports.id", ondelete="CASCADE")),
                        sa.Column("digest", sa.String(64)), timestamp(), sa.UniqueConstraint("version_id","digest"))
    answers = table("application_answers", ref("job_id", "jobs"), version(),
                    sa.Column("kind", sa.String(12), nullable=False),
                    sa.Column("ciphertext", sa.Text, nullable=False),
                    sa.Column("nonce", sa.String(64), nullable=False), timestamp())
    return research, versions, facts, claims, links, exports, submissions, answers
