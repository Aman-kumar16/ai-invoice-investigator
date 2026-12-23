"""Add an independent demo order awaiting its first receipt."""

from datetime import date

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"

orders = sa.table(
    "purchase_orders",
    sa.column("number"),
    sa.column("supplier_id"),
    sa.column("currency"),
    sa.column("issued_date", sa.Date),
    sa.column("status"),
)
lines = sa.table(
    "purchase_order_lines",
    sa.column("po_number"),
    sa.column("number"),
    sa.column("description"),
    sa.column("quantity"),
    sa.column("unit"),
    sa.column("unit_price"),
)


def upgrade():
    op.bulk_insert(
        orders,
        [
            {
                "number": "PO-002",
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
                "po_number": "PO-002",
                "number": "1",
                "description": "USB-C docking station",
                "quantity": 10,
                "unit": "C62",
                "unit_price": 100,
            }
        ],
    )


def downgrade():
    op.execute(lines.delete().where(lines.c.po_number == "PO-002"))
    op.execute(orders.delete().where(orders.c.number == "PO-002"))
