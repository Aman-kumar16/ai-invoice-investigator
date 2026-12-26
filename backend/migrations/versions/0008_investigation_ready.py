"""Allow investigations to wait before their first provider request."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"


def upgrade():
    op.add_column("investigations", sa.Column("available_at", sa.DateTime(timezone=True)))


def downgrade():
    op.drop_column("investigations", "available_at")
