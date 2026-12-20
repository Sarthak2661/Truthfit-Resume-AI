"""Read-only preflight. Does not change the production acknowledgment flag."""
import os
from sqlalchemy import text
from apps.api.app.db.database import get_engine, assert_database_schema_current
from apps.api.app.db.models import HISTORY_TABLES


def verify():
    url = os.environ.get("DATABASE_URL", "")
    if not url.startswith("postgresql+psycopg://"):
        raise RuntimeError("Provide a hosted PostgreSQL psycopg URL.")
    engine = get_engine()
    if engine.url.host in (None, "localhost", "127.0.0.1", "::1"):
        raise RuntimeError("Local PostgreSQL cannot establish hosted readiness.")
    with engine.connect() as connection:
        connection.execute(text("SET TRANSACTION READ ONLY"))
        if not connection.scalar(text("SELECT ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()")):
            raise RuntimeError("Database connection is not using TLS.")
        assert_database_schema_current()
        for table in HISTORY_TABLES:
            if not connection.scalar(text("SELECT relrowsecurity FROM pg_class WHERE oid=to_regclass(:name)"),
                                     {"name": table.name}):
                raise RuntimeError("Missing row-level protection on " + table.name)
            connection.execute(table.select().limit(0))
        print("PostgreSQL TLS, revision and history table protections verified. Test accounts and schedulers separately.")


if __name__ == "__main__":
    verify()
