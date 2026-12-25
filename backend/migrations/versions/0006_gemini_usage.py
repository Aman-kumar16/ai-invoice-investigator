"""Persist a shared Gemini request budget."""

from datetime import date

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade():
    usage = op.create_table(
        "gemini_usage",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("day", sa.Date, nullable=False),
        sa.Column("daily_count", sa.Integer, nullable=False),
        sa.Column("recent_requests", sa.JSON, nullable=False),
    )
    op.bulk_insert(
        usage, [{"id": 1, "day": date(1970, 1, 1), "daily_count": 0, "recent_requests": []}]
    )


def downgrade():
    op.drop_table("gemini_usage")
