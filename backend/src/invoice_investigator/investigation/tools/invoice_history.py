"""Read prior invoice facts within the active invoice's session only."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...db.v1.models import Invoice, InvoiceLine
from ..result import Evidence
from . import LIMIT, Arguments, Scope, SearchTerm


class Search(Arguments):
    term: SearchTerm


def search(db: Session, scope: Scope, args: Search) -> list[Evidence]:
    statement = (
        select(Invoice)
        .where(
            Invoice.session_id == scope.session_id,
            Invoice.id != scope.invoice_id,
            (Invoice.po_number == args.term) | (Invoice.invoice_number == args.term),
        )
        .order_by(Invoice.created_at.desc(), Invoice.id)
        .limit(LIMIT)
    )
    results = []
    for invoice in db.scalars(statement):
        lines = db.execute(
            select(InvoiceLine.po_line_reference, InvoiceLine.quantity)
            .where(InvoiceLine.invoice_id == invoice.id)
            .order_by(InvoiceLine.po_line_reference, InvoiceLine.id)
            .limit(LIMIT)
        )
        details = "; ".join(f"line {reference}: {quantity}" for reference, quantity in lines)
        results.append(
            Evidence(
                ref=f"invoice:{invoice.id}",
                excerpt=(
                    f"{invoice.invoice_number}; {invoice.po_number}; supplier {invoice.supplier_id}; "
                    f"validation {invoice.validation_status}; approval {invoice.approval_status}; {details}."
                ),
            )
        )
    return results
