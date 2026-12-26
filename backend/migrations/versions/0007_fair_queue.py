"""Track when each demo session last received a worker turn."""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade():
    op.add_column("sessions", sa.Column("last_served_at", sa.DateTime(timezone=True)))


def downgrade():
    op.drop_column("sessions", "last_served_at")
