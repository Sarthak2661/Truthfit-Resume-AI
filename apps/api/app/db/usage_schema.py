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
