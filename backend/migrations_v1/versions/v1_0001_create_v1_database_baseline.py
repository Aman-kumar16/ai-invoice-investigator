"""Create the V1 database baseline.

Revision ID: v1_0001
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "v1_0001"
down_revision = None
branch_labels = None
depends_on = None

SESSION_ID = "nullif(current_setting('invoice_investigator.session_id', true), '')"
INVOICE_CHILDREN = ("invoice_lines", "investigations", "audit_events", "processing_jobs")


def install_session_policies():
    policies = {"invoices": f"session_id = {SESSION_ID}"}
    for table in INVOICE_CHILDREN:
        policies[table] = f"EXISTS (SELECT 1 FROM invoices WHERE invoices.id = {table}.invoice_id)"
    for table, condition in policies.items():
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY session_access ON {table} USING ({condition}) WITH CHECK ({condition})"
        )


def install_order_link_checks():
    # Keep the agreed invoice line columns. Touch the invoice row to serialize
    # line matching with order changes, including at higher isolation levels.
    op.execute("""
        CREATE FUNCTION check_invoice_line_order() RETURNS trigger
        LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
        DECLARE
            invoice_order_id varchar;
            line_order_id varchar;
        BEGIN
            IF NEW.purchase_order_line_id IS NULL THEN
                RETURN NEW;
            END IF;
            UPDATE invoices SET purchase_order_id = purchase_order_id
                WHERE id = NEW.invoice_id RETURNING purchase_order_id INTO invoice_order_id;
            SELECT purchase_order_id INTO line_order_id FROM purchase_order_lines
                WHERE id = NEW.purchase_order_line_id;
            IF invoice_order_id IS NULL OR invoice_order_id IS DISTINCT FROM line_order_id THEN
                RAISE EXCEPTION 'Verified line must belong to the verified invoice order'
                    USING ERRCODE = '23514', CONSTRAINT = 'ck_invoice_line_order';
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER check_invoice_line_order
        BEFORE INSERT OR UPDATE OF invoice_id, purchase_order_line_id ON invoice_lines
        FOR EACH ROW EXECUTE FUNCTION check_invoice_line_order()
    """)
    op.execute("""
        CREATE FUNCTION check_invoice_order_change() RETURNS trigger
        LANGUAGE plpgsql SET search_path FROM CURRENT AS $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM invoice_lines
                JOIN purchase_order_lines ON purchase_order_lines.id =
                    invoice_lines.purchase_order_line_id
                WHERE invoice_lines.invoice_id = OLD.id
                    AND purchase_order_lines.purchase_order_id IS DISTINCT FROM NEW.purchase_order_id
            ) THEN
                RAISE EXCEPTION 'Clear verified lines before changing the verified invoice order'
                    USING ERRCODE = '23514', CONSTRAINT = 'ck_invoice_line_order';
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER check_invoice_order_change
        BEFORE UPDATE OF purchase_order_id ON invoices
        FOR EACH ROW WHEN (OLD.purchase_order_id IS DISTINCT FROM NEW.purchase_order_id)
        EXECUTE FUNCTION check_invoice_order_change()
    """)
    # A stable PO line belongs to its original order, including for its receipts.
    op.execute("""
        CREATE FUNCTION prevent_order_line_move() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'A purchase order line cannot move to another order'
                USING ERRCODE = '23514', CONSTRAINT = 'ck_purchase_order_line_owner';
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER prevent_order_line_move
        BEFORE UPDATE OF purchase_order_id ON purchase_order_lines
        FOR EACH ROW WHEN (OLD.purchase_order_id IS DISTINCT FROM NEW.purchase_order_id)
        EXECUTE FUNCTION prevent_order_line_move()
    """)


def upgrade():
    op.create_table(
        "gemini_usage",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("daily_count", sa.Integer(), nullable=False),
        sa.Column("recent_requests", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "sessions",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_served_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_sessions_expires_at"), "sessions", ["expires_at"], unique=False)
    op.create_table(
        "suppliers",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("vat_id", sa.String(), nullable=True),
        sa.Column("address", sa.String(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("vat_id"),
    )
    op.create_table(
        "purchase_orders",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("po_number", sa.String(), nullable=False),
        sa.Column("supplier_id", sa.String(), nullable=False),
        sa.Column("currency", sa.String(), nullable=False),
        sa.Column("issued_date", sa.Date(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "approved",
                name="ck_purchase_orders_status",
                native_enum=False,
                create_constraint=True,
            ),
            server_default="approved",
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["suppliers.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "supplier_id", name="uq_purchase_orders_id_supplier_id"),
        sa.UniqueConstraint("po_number"),
    )
    op.create_index(
        op.f("ix_purchase_orders_supplier_id"), "purchase_orders", ["supplier_id"], unique=False
    )
    op.create_table(
        "emails",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("thread_id", sa.String(), nullable=False),
        sa.Column("supplier_id", sa.String(), nullable=False),
        sa.Column("purchase_order_id", sa.String(), nullable=True),
        sa.Column("sender", sa.String(), nullable=False),
        sa.Column("recipient", sa.String(), nullable=False),
        sa.Column("subject", sa.String(), nullable=False),
        sa.Column("body", sa.String(), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["purchase_order_id", "supplier_id"],
            ["purchase_orders.id", "purchase_orders.supplier_id"],
            name="fk_emails_po_supplier",
        ),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["suppliers.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_emails_purchase_order_id"), "emails", ["purchase_order_id"], unique=False
    )
    op.create_index(
        "ix_emails_supplier_sent_at", "emails", ["supplier_id", "sent_at"], unique=False
    )
    op.create_index("ix_emails_thread_sent_at", "emails", ["thread_id", "sent_at"], unique=False)
    op.create_table(
        "invoices",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("session_id", sa.String(), nullable=False),
        sa.Column("invoice_number", sa.String(), nullable=True),
        sa.Column("po_number", sa.String(), nullable=True),
        sa.Column("purchase_order_id", sa.String(), nullable=True),
        sa.Column("supplier_name", sa.String(), nullable=True),
        sa.Column("supplier_vat_id", sa.String(), nullable=True),
        sa.Column("supplier_id", sa.String(), nullable=True),
        sa.Column("invoice_date", sa.Date(), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("currency", sa.String(), nullable=True),
        sa.Column("net_amount", sa.Numeric(precision=23, scale=8), nullable=True),
        sa.Column("tax_amount", sa.Numeric(precision=23, scale=8), nullable=True),
        sa.Column("gross_amount", sa.Numeric(precision=23, scale=8), nullable=True),
        sa.Column(
            "validation_status",
            sa.Enum(
                "pending",
                "matched",
                "exception",
                name="ck_invoices_validation_status",
                native_enum=False,
                create_constraint=True,
            ),
            server_default="pending",
            nullable=False,
        ),
        sa.Column(
            "approval_status",
            sa.Enum(
                "pending",
                "approved",
                "rejected",
                name="ck_invoices_approval_status",
                native_enum=False,
                create_constraint=True,
            ),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("validation_results", JSONB(none_as_null=True), nullable=True),
        sa.Column("file_name", sa.String(), nullable=False),
        sa.Column("file_path", sa.String(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "purchase_order_id IS NULL OR supplier_id IS NOT NULL",
            name="ck_invoices_po_requires_supplier",
        ),
        sa.ForeignKeyConstraint(
            ["purchase_order_id", "supplier_id"],
            ["purchase_orders.id", "purchase_orders.supplier_id"],
            name="fk_invoices_po_supplier",
        ),
        sa.ForeignKeyConstraint(["session_id"], ["sessions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["supplier_id"],
            ["suppliers.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_invoices_purchase_order_id"), "invoices", ["purchase_order_id"], unique=False
    )
    op.create_index(op.f("ix_invoices_session_id"), "invoices", ["session_id"], unique=False)
    op.create_index(op.f("ix_invoices_supplier_id"), "invoices", ["supplier_id"], unique=False)
    op.create_table(
        "purchase_order_lines",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("purchase_order_id", sa.String(), nullable=False),
        sa.Column("line_reference", sa.String(), nullable=False),
        sa.Column("item_name", sa.String(), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=23, scale=8), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=23, scale=8), nullable=False),
        sa.Column("unit_of_measure", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(
            ["purchase_order_id"],
            ["purchase_orders.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "purchase_order_id", "line_reference", name="uq_po_lines_order_reference"
        ),
    )
    op.create_table(
        "audit_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("invoice_id", sa.String(), nullable=False),
        sa.Column("event_type", sa.String(), nullable=False),
        sa.Column("details", JSONB(), server_default="{}", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["invoice_id"], ["invoices.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_audit_events_invoice_id"), "audit_events", ["invoice_id"], unique=False
    )
    op.create_table(
        "goods_receipts",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("purchase_order_line_id", sa.String(), nullable=False),
        sa.Column("received_quantity", sa.Numeric(precision=23, scale=8), nullable=False),
        sa.Column("received_date", sa.Date(), nullable=False),
        sa.ForeignKeyConstraint(
            ["purchase_order_line_id"],
            ["purchase_order_lines.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_goods_receipts_purchase_order_line_id"),
        "goods_receipts",
        ["purchase_order_line_id"],
        unique=False,
    )
    op.create_table(
        "investigations",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("invoice_id", sa.String(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "completed",
                "resolved",
                name="ck_investigations_status",
                native_enum=False,
                create_constraint=True,
            ),
            server_default="pending",
            nullable=False,
        ),
        sa.Column("findings", sa.String(), nullable=True),
        sa.Column("evidence", JSONB(none_as_null=True), nullable=True),
        sa.Column("recommendation", sa.String(), nullable=True),
        sa.Column("resolution_notes", sa.String(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["invoice_id"], ["invoices.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("invoice_id"),
    )
    op.create_table(
        "invoice_lines",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("invoice_id", sa.String(), nullable=False),
        sa.Column("purchase_order_line_id", sa.String(), nullable=True),
        sa.Column("po_line_reference", sa.String(), nullable=True),
        sa.Column("item_name", sa.String(), nullable=True),
        sa.Column("quantity", sa.Numeric(precision=23, scale=8), nullable=True),
        sa.Column("unit_of_measure", sa.String(), nullable=True),
        sa.Column("unit_price", sa.Numeric(precision=23, scale=8), nullable=True),
        sa.Column("net_amount", sa.Numeric(precision=23, scale=8), nullable=True),
        sa.Column("vat_rate", sa.Numeric(precision=23, scale=8), nullable=True),
        sa.ForeignKeyConstraint(["invoice_id"], ["invoices.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["purchase_order_line_id"],
            ["purchase_order_lines.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_invoice_lines_invoice_id"), "invoice_lines", ["invoice_id"], unique=False
    )
    op.create_index(
        op.f("ix_invoice_lines_purchase_order_line_id"),
        "invoice_lines",
        ["purchase_order_line_id"],
        unique=False,
    )
    op.create_table(
        "processing_jobs",
        sa.Column("invoice_id", sa.String(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "queued",
                "processing",
                "completed",
                "failed",
                name="ck_processing_jobs_status",
                native_enum=False,
                create_constraint=True,
            ),
            server_default="queued",
            nullable=False,
        ),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "available_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("error", sa.String(), nullable=True),
        sa.ForeignKeyConstraint(["invoice_id"], ["invoices.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("invoice_id"),
    )
    op.create_index(
        "ix_processing_jobs_status_available_at",
        "processing_jobs",
        ["status", "available_at"],
        unique=False,
    )
    # The existing Gemini budget locks and updates singleton row 1.
    op.execute(
        "INSERT INTO gemini_usage (id, day, daily_count, recent_requests) "
        "VALUES (1, CURRENT_DATE, 0, '[]')"
    )
    install_order_link_checks()
    install_session_policies()


def downgrade():
    op.drop_index("ix_processing_jobs_status_available_at", table_name="processing_jobs")
    op.drop_table("processing_jobs")
    op.drop_index(op.f("ix_invoice_lines_purchase_order_line_id"), table_name="invoice_lines")
    op.drop_index(op.f("ix_invoice_lines_invoice_id"), table_name="invoice_lines")
    op.drop_table("invoice_lines")
    op.drop_table("investigations")
    op.drop_index(op.f("ix_goods_receipts_purchase_order_line_id"), table_name="goods_receipts")
    op.drop_table("goods_receipts")
    op.drop_index(op.f("ix_audit_events_invoice_id"), table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_table("purchase_order_lines")
    op.drop_index(op.f("ix_invoices_supplier_id"), table_name="invoices")
    op.drop_index(op.f("ix_invoices_session_id"), table_name="invoices")
    op.drop_index(op.f("ix_invoices_purchase_order_id"), table_name="invoices")
    op.drop_table("invoices")
    op.drop_index("ix_emails_thread_sent_at", table_name="emails")
    op.drop_index("ix_emails_supplier_sent_at", table_name="emails")
    op.drop_index(op.f("ix_emails_purchase_order_id"), table_name="emails")
    op.drop_table("emails")
    op.drop_index(op.f("ix_purchase_orders_supplier_id"), table_name="purchase_orders")
    op.drop_table("purchase_orders")
    op.drop_table("suppliers")
    op.drop_index(op.f("ix_sessions_expires_at"), table_name="sessions")
    op.drop_table("sessions")
    op.drop_table("gemini_usage")
    op.execute("DROP FUNCTION check_invoice_line_order()")
    op.execute("DROP FUNCTION check_invoice_order_change()")
    op.execute("DROP FUNCTION prevent_order_line_move()")
