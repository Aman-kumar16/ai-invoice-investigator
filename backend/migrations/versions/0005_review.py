"""Keep review state and a session-lifetime event trail."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade():
    op.add_column(
        "invoices", sa.Column("decision", sa.String, nullable=False, server_default="pending")
    )
    for name in ("recipient", "demo_update"):
        op.add_column("invoices", sa.Column(name, sa.String))
    for name in ("replaces", "replaced_by"):
        # SQLite supports inline references on nullable added columns.
        op.add_column(
            "invoices",
            sa.Column(name, sa.String, sa.ForeignKey("invoices.id", ondelete="SET NULL")),
            inline_references=True,
        )
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column(
            "invoice_id",
            sa.String,
            sa.ForeignKey("invoices.id", ondelete="CASCADE"),
            index=True,
            nullable=False,
        ),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor", sa.String, nullable=False),
        sa.Column("action", sa.String, nullable=False),
        sa.Column("note", sa.String),
        sa.Column("details", sa.JSON, nullable=False),
    )


def downgrade():
    op.drop_table("audit_events")
    for name in ("replaces", "replaced_by", "decision", "recipient", "demo_update"):
        op.drop_column("invoices", name)
