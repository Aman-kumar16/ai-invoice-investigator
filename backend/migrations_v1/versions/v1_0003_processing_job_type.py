"""Identify the work performed by each invoice's processing job."""

import sqlalchemy as sa
from alembic import op

revision = "v1_0003"
down_revision = "v1_0002"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "processing_jobs",
        sa.Column("job_type", sa.String(18), nullable=False, server_default="invoice_processing"),
    )
    op.create_check_constraint(
        "ck_processing_jobs_job_type",
        "processing_jobs",
        "job_type IN ('invoice_processing', 'investigation')",
    )


def downgrade():
    op.drop_constraint("ck_processing_jobs_job_type", "processing_jobs", type_="check")
    op.drop_column("processing_jobs", "job_type")
