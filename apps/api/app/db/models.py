from datetime import date, datetime, timezone
from uuid import uuid4

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import JSON


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return uuid4().hex


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    auth_subject: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    email: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    resumes: Mapped[list["Resume"]] = relationship(back_populates="user")
    jobs: Mapped[list["Job"]] = relationship(back_populates="user")
    analysis_runs: Mapped[list["AnalysisRun"]] = relationship(back_populates="user")


class DailyAnalysisUsage(Base):
    __tablename__ = "daily_analysis_usage"
    __table_args__ = (UniqueConstraint("user_id", "usage_date", name="uq_daily_analysis_usage_user_date"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    usage_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    used_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class Resume(Base):
    __tablename__ = "resumes"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    parsed_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    redacted_text: Mapped[str] = mapped_column(Text, nullable=False)
    encrypted_original: Mapped[str | None] = mapped_column(Text, nullable=True)
    encryption_nonce: Mapped[str | None] = mapped_column(String(255), nullable=True)
    original_retained: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    user: Mapped[User] = relationship(back_populates="resumes")
    analysis_runs: Mapped[list["AnalysisRun"]] = relationship(back_populates="resume")


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    company: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    user: Mapped[User] = relationship(back_populates="jobs")
    analysis_runs: Mapped[list["AnalysisRun"]] = relationship(back_populates="job")


class AnalysisRun(Base):
    __tablename__ = "analysis_runs"
    __table_args__ = (
        UniqueConstraint("user_id", "idempotency_key", name="uq_analysis_runs_user_id_idempotency_key"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    resume_id: Mapped[str] = mapped_column(ForeignKey("resumes.id"), index=True, nullable=False)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="pending", index=True, nullable=False)
    provider: Mapped[str] = mapped_column(String(80), nullable=False)
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    posting_key: Mapped[str | None] = mapped_column(String(64), unique=True)
    application_versions: Mapped[list | None] = mapped_column(JSON, nullable=True)
    processing_deadline: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    request_fingerprint: Mapped[str | None] = mapped_column(String(64), nullable=True)
    prompt_version: Mapped[str] = mapped_column(String(32), default="v1", nullable=False)
    schema_version: Mapped[str] = mapped_column(String(32), default="v1", nullable=False)
    consent_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    consented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    overall_score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    result_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)

    user: Mapped[User] = relationship(back_populates="analysis_runs")
    resume: Mapped[Resume] = relationship(back_populates="analysis_runs")
    job: Mapped[Job] = relationship(back_populates="analysis_runs")
    evidence: Mapped[list["Evidence"]] = relationship(back_populates="analysis_run")
    agent_events: Mapped[list["AgentEvent"]] = relationship(back_populates="analysis_run")
    skill_gaps: Mapped[list["SkillGap"]] = relationship(back_populates="analysis_run")


class Evidence(Base):
    __tablename__ = "evidence"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    analysis_run_id: Mapped[str] = mapped_column(ForeignKey("analysis_runs.id"), index=True, nullable=False)
    requirement: Mapped[str] = mapped_column(Text, nullable=False)
    resume_evidence: Mapped[str] = mapped_column(Text, default="", nullable=False)
    evidence_type: Mapped[str] = mapped_column(String(80), default="general", nullable=False)
    confidence: Mapped[str] = mapped_column(String(40), default="unknown", nullable=False)
    verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    analysis_run: Mapped[AnalysisRun] = relationship(back_populates="evidence")


class AgentEvent(Base):
    __tablename__ = "agent_events"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    analysis_run_id: Mapped[str] = mapped_column(ForeignKey("analysis_runs.id"), index=True, nullable=False)
    agent_name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(50), nullable=False)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_type: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    estimated_cost_micros: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    analysis_run: Mapped[AnalysisRun] = relationship(back_populates="agent_events")


class SkillGap(Base):
    __tablename__ = "skill_gaps"
    __table_args__ = (
        UniqueConstraint("analysis_run_id", "normalized_skill", name="uq_skill_gaps_run_skill"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=new_id)
    analysis_run_id: Mapped[str] = mapped_column(ForeignKey("analysis_runs.id"), index=True, nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    normalized_skill: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    display_skill: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    analysis_run: Mapped[AnalysisRun] = relationship(back_populates="skill_gaps")


class MasterResume(Base):
    __tablename__ = "master_resumes"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    ciphertext: Mapped[str] = mapped_column(Text)
    nonce: Mapped[str] = mapped_column(String(255))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


from apps.api.app.db.history_schema import define  # noqa: E402

HISTORY_TABLES = define(Base.metadata)

from apps.api.app.db.usage_schema import define_usage  # noqa: E402

usage = define_usage(Base.metadata)
