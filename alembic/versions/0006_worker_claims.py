"""Add processing deadlines for atomic worker claims and stalled-run recovery."""
from alembic import op
import sqlalchemy as sa

revision = "0006_worker_claims"
down_revision = "0005_quality_controls"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("analysis_runs", sa.Column("processing_deadline", sa.DateTime(timezone=True), nullable=True))
    op.create_index("ix_analysis_runs_processing_deadline", "analysis_runs", ["processing_deadline"])


def downgrade():
    op.drop_index("ix_analysis_runs_processing_deadline", table_name="analysis_runs")
    op.drop_column("analysis_runs", "processing_deadline")
