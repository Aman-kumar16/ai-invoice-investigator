"""Allow failed invoice validation and investigation statuses."""

from alembic import op

revision = "v1_0004"
down_revision = "v1_0003"
branch_labels = None
depends_on = None


def replace_status_checks(*, allow_failed: bool) -> None:
    failed = ", 'failed'" if allow_failed else ""
    op.drop_constraint("ck_invoices_validation_status", "invoices", type_="check")
    op.create_check_constraint(
        "ck_invoices_validation_status",
        "invoices",
        f"validation_status IN ('pending', 'matched', 'exception'{failed})",
    )
    op.drop_constraint("ck_investigations_status", "investigations", type_="check")
    op.create_check_constraint(
        "ck_investigations_status",
        "investigations",
        f"status IN ('pending', 'completed', 'resolved'{failed})",
    )


def upgrade():
    replace_status_checks(allow_failed=True)


def downgrade():
    # PostgreSQL rejects the downgrade if a row still uses the newer status.
    replace_status_checks(allow_failed=False)
