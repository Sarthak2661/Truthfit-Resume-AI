"""Application posting identity and independent draft snapshots."""
import sqlalchemy as sa
from alembic import op

revision = "0008_applications"
down_revision = "0007_master_resume"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("analysis_runs", sa.Column("posting_key", sa.String(64)))
    op.add_column("analysis_runs", sa.Column("application_versions", sa.JSON()))
    op.create_index("ix_application_posting", "analysis_runs", ["posting_key"], unique=True)


def downgrade():
    op.drop_index("ix_application_posting", table_name="analysis_runs")
    op.drop_column("analysis_runs", "application_versions")
    op.drop_column("analysis_runs", "posting_key")
