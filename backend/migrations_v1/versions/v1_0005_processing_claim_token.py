"""Identify a processing lease independently of the retry counter."""

import sqlalchemy as sa
from alembic import op

revision = "v1_0005"
down_revision = "v1_0004"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("processing_jobs", sa.Column("claim_token", sa.String(), nullable=True))


def downgrade():
    op.drop_column("processing_jobs", "claim_token")
