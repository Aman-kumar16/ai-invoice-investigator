"""Resolve purchase orders and retrieve their line facts."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...db.v1.models import PurchaseOrder, PurchaseOrderLine
from ..result import Evidence
from . import LIMIT, Arguments, Scope, SearchTerm


class Search(Arguments):
    term: SearchTerm


def describe(db: Session, order: PurchaseOrder) -> Evidence:
    lines = db.scalars(
        select(PurchaseOrderLine)
        .where(PurchaseOrderLine.purchase_order_id == order.id)
        .order_by(PurchaseOrderLine.line_reference)
        .limit(LIMIT)
    ).all()
    details = [
        f"Line {line.line_reference} (ID {line.id}): {line.item_name}, "
        f"{line.quantity:f} {line.unit_of_measure} at {line.unit_price:.2f} {order.currency}."
        for line in lines
    ]
    return Evidence(
        ref=f"po:{order.id}",
        excerpt="\n".join(
            [
                f"{order.po_number}, supplier {order.supplier_id}, {order.status}, issued {order.issued_date}.",
                *details,
            ]
        ),
    )


def search(db: Session, scope: Scope, args: Search) -> list[Evidence]:
    statement = (
        select(PurchaseOrder)
        .where(
            (PurchaseOrder.po_number == args.term)
            | (PurchaseOrder.supplier_id == args.term)
            | PurchaseOrder.lines.any(
                PurchaseOrderLine.item_name.icontains(args.term, autoescape=True)
            )
        )
        .order_by(PurchaseOrder.po_number)
        .limit(LIMIT)
    )
    return [describe(db, order) for order in db.scalars(statement)]
