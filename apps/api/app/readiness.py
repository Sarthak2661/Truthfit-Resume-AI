"""Prevent accidental production ingestion before the operator verifies hosting."""
import os

from apps.api.app import config
from apps.api.app.db.database import database_url
from source.services.privacy_storage import decrypt_retained_text, encrypt_retained_text


def require_production_controls():
    if config.runtime_environment() != "production":
        return
    if os.getenv("TRUTHFIT_HOSTED_VERIFIED") != "true":
        raise RuntimeError("Hosted checks pending. Complete the deployment checklist before enabling production.")
    if not database_url().startswith(("postgresql://", "postgresql+psycopg://")):
        raise RuntimeError("Production requires PostgreSQL.")
    if config.analysis_queue_backend() != "rq" or config.rate_limit_backend() != "redis":
        raise RuntimeError("Production requires RQ and shared Redis rate limiting.")
    config.supabase_auth_settings()
    if not config.redis_url().startswith("rediss://"):
        raise RuntimeError("Use a TLS Redis connection in production.")
    if decrypt_retained_text(*encrypt_retained_text("storage check")) != "storage check":
        raise RuntimeError("Cannot verify storage encryption.")
