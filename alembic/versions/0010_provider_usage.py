from alembic import op
import sqlalchemy as sa


def define_usage(metadata):
    return sa.Table(
        "provider_usage",
        metadata,
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("user_id", sa.String(32), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("started", sa.DateTime(timezone=True), nullable=False),
        sa.Column("provider", sa.String(64), nullable=False),
        sa.Column("model", sa.String(200), nullable=False),
        sa.Column("tokens", sa.Integer),
        sa.Column("cost", sa.BigInteger),
        sa.Column("maximum", sa.BigInteger, nullable=False),
        sa.Column("settled", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("reserved", sa.BigInteger, nullable=False),
        sa.Index("ix_usage_owner_time", "user_id", "started"),
    )


revision = "0010_provider_usage"
down_revision = "0009_history"


def upgrade():
    connection = op.get_bind()
    metadata = sa.MetaData()
    sa.Table("users", metadata, sa.Column("id", sa.String(32), primary_key=True))
    define_usage(metadata).create(connection)
    if connection.dialect.name == "postgresql":
        op.execute("ALTER TABLE provider_usage ENABLE ROW LEVEL SECURITY")


def downgrade():
    op.drop_table("provider_usage")
