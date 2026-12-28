"""Read procurement records from the V1 schema."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.v1.models import GoodsReceipt, PurchaseOrder, PurchaseOrderLine, Supplier


def suppliers(db: Session):
    return db.scalars(select(Supplier).order_by(Supplier.name, Supplier.id)).all()


def purchase_orders(db: Session, supplier_id: str | None):
    statement = select(PurchaseOrder).order_by(PurchaseOrder.po_number)
    if supplier_id is not None:
        statement = statement.where(PurchaseOrder.supplier_id == supplier_id)
    return db.scalars(statement).all()


def order_lines(db: Session, purchase_order_id: str):
    return db.scalars(
        select(PurchaseOrderLine)
        .where(PurchaseOrderLine.purchase_order_id == purchase_order_id)
        .order_by(PurchaseOrderLine.line_reference)
    ).all()


def goods_receipts(
    db: Session, *, purchase_order_id: str | None = None, line_id: str | None = None
):
    statement = select(GoodsReceipt).order_by(GoodsReceipt.received_date, GoodsReceipt.id)
    if purchase_order_id is not None:
        statement = statement.join(GoodsReceipt.purchase_order_line).where(
            PurchaseOrderLine.purchase_order_id == purchase_order_id
        )
    if line_id is not None:
        statement = statement.where(GoodsReceipt.purchase_order_line_id == line_id)
    return db.scalars(statement).all()
