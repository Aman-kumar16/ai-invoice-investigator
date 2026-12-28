"""Persist invoice-level additional charges."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "v1_0002"
down_revision = "v1_0001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "invoices",
        sa.Column(
            "additional_charges",
            JSONB(none_as_null=True),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_invoices_additional_charges",
        "invoices",
        "jsonb_typeof(additional_charges) = 'array' "
        "AND NOT jsonb_path_exists(additional_charges, "
        '\'$[*] ? (@.type() != "object" || '
        '!(exists(@.description)) || @.description.type() != "string" || '
        '!(exists(@.amount)) || @.amount.type() != "number")\')',
    )


def downgrade():
    op.drop_constraint("ck_invoices_additional_charges", "invoices", type_="check")
    op.drop_column("invoices", "additional_charges")
