"""Retrieve recorded receipt facts for an explicit purchase order or line."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...db.v1.models import GoodsReceipt, PurchaseOrder, PurchaseOrderLine
from ..result import Evidence
from . import LIMIT, Arguments, Scope, SearchTerm


class Search(Arguments):
    po_number: SearchTerm
    line_reference: SearchTerm | None = None


def search(db: Session, scope: Scope, args: Search) -> list[Evidence]:
    statement = (
        select(GoodsReceipt, PurchaseOrderLine)
        .join(PurchaseOrderLine)
        .join(PurchaseOrder)
        .where(PurchaseOrder.po_number == args.po_number)
        .order_by(GoodsReceipt.received_date, GoodsReceipt.id)
        .limit(LIMIT)
    )
    if args.line_reference:
        statement = statement.where(PurchaseOrderLine.line_reference == args.line_reference)
    return [
        Evidence(
            ref=f"receipt:{receipt.id}",
            excerpt=(
                f"{receipt.received_date}: {receipt.received_quantity:f} {line.unit_of_measure} "
                f"received for {args.po_number} line {line.line_reference} (ID {line.id})."
            ),
        )
        for receipt, line in db.execute(statement)
    ]
