"""Store three-way match snapshots and seed the shared synthetic procurement records."""

from datetime import date

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade():
    op.add_column("invoices", sa.Column("matching", sa.JSON()))
    orders = op.create_table(
        "purchase_orders",
        sa.Column("number", sa.String, primary_key=True),
        sa.Column("supplier_id", sa.String, sa.ForeignKey("suppliers.id"), nullable=False),
        sa.Column("currency", sa.String, nullable=False),
        sa.Column("issued_date", sa.Date, nullable=False),
        sa.Column("status", sa.String, nullable=False),
    )
    lines = op.create_table(
        "purchase_order_lines",
        sa.Column(
            "po_number", sa.String, sa.ForeignKey("purchase_orders.number"), primary_key=True
        ),
        sa.Column("number", sa.String, primary_key=True),
        sa.Column("description", sa.String, nullable=False),
        sa.Column("quantity", sa.Numeric(23, 8), nullable=False),
        sa.Column("unit", sa.String, nullable=False),
        sa.Column("unit_price", sa.Numeric(23, 8), nullable=False),
    )
    receipts = op.create_table(
        "goods_receipts",
        sa.Column("receipt_id", sa.String, primary_key=True),
        sa.Column("po_number", sa.String, primary_key=True),
        sa.Column("line_number", sa.String, primary_key=True),
        sa.Column("received_date", sa.Date, nullable=False),
        sa.Column("quantity", sa.Numeric(23, 8), nullable=False),
        sa.Column("unit", sa.String, nullable=False),
        sa.ForeignKeyConstraint(
            ["po_number", "line_number"],
            ["purchase_order_lines.po_number", "purchase_order_lines.number"],
        ),
    )
    op.bulk_insert(
        orders,
        [
            {
                "number": "PO-001",
                "supplier_id": "SUP-001",
                "currency": "EUR",
                "issued_date": date(2026, 12, 1),
                "status": "approved",
            }
        ],
    )
    op.bulk_insert(
        lines,
        [
            {
                "po_number": "PO-001",
                "number": "1",
                "description": "USB-C docking station",
                "quantity": 10,
                "unit": "C62",
                "unit_price": 100,
            }
        ],
    )
    op.bulk_insert(
        receipts,
        [
            {
                "receipt_id": "GR-001",
                "po_number": "PO-001",
                "line_number": "1",
                "received_date": date(2026, 12, 9),
                "quantity": 10,
                "unit": "C62",
            }
        ],
    )


def downgrade():
    op.drop_table("goods_receipts")
    op.drop_table("purchase_order_lines")
    op.drop_table("purchase_orders")
    op.drop_column("invoices", "matching")
