"""Encrypted master resumes and explicit analysis child ownership."""
import sqlalchemy as sa
from alembic import op

revision = "0007_master_resume"
down_revision = "0006_worker_claims"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "master_resumes",
        sa.Column("user_id", sa.String(32), sa.ForeignKey("users.id"), primary_key=True),
        sa.Column("ciphertext", sa.Text(), nullable=False),
        sa.Column("nonce", sa.String(255), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False, index=True),
    )
    for table in ("evidence", "agent_events"):
        op.add_column(table, sa.Column("user_id", sa.String(32)))
        op.execute(f"UPDATE {table} SET user_id = (SELECT user_id FROM analysis_runs WHERE id = {table}.analysis_run_id)")
        with op.batch_alter_table(table) as batch:
            batch.alter_column("user_id", existing_type=sa.String(32), nullable=False)
            batch.create_foreign_key(f"fk_{table}_owner", "users", ["user_id"], ["id"])


def downgrade():
    for table in ("evidence", "agent_events"):
        with op.batch_alter_table(table) as batch:
            batch.drop_constraint(f"fk_{table}_owner", type_="foreignkey")
            batch.drop_column("user_id")
    op.drop_table("master_resumes")
