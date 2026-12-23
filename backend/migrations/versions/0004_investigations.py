"""Persist one independently queued investigation per held invoice."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade():
    op.create_table(
        "investigations",
        sa.Column(
            "invoice_id",
            sa.String,
            sa.ForeignKey("invoices.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("status", sa.String, nullable=False, index=True),
        sa.Column("result", sa.JSON),
        sa.Column("error", sa.String),
    )


def downgrade():
    op.drop_table("investigations")
