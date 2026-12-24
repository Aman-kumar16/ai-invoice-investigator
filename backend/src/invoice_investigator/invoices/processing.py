"""Persist extracted fields, line items and the independent match outcome."""

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from ..db.models import InvoiceLine, InvoiceRecord
from ..extraction import validate_invoice
from ..matching.service import match_invoice
from .schemas import InvoiceData
from .suppliers import identify_supplier


def number(value: str | None) -> Decimal | None:
    return Decimal(value) if value is not None else None


def save_result(db: Session, invoice: InvoiceRecord, data: InvoiceData) -> None:
    invoice.extracted = data.model_dump()
    invoice.invoice_number = data.invoice_number
    invoice.invoice_date = date.fromisoformat(data.invoice_date) if data.invoice_date else None
    invoice.payment_due_date = (
        date.fromisoformat(data.payment_due_date) if data.payment_due_date else None
    )
    invoice.currency = data.currency
    invoice.net_total = number(data.net_total)
    invoice.vat_total = number(data.vat_total)
    invoice.gross_total = number(data.gross_total)
    invoice.po_number = data.po_number
    invoice.supplier_id = identify_supplier(db, data)
    warnings = validate_invoice(data)
    if not invoice.supplier_id:
        warnings.append("No unique matching supplier in demo records.")
    invoice.warnings = warnings
    result = match_invoice(db, invoice, data)
    invoice.matching = result.model_dump()
    invoice.validation_status = result.status
    for position, line in enumerate(data.lines, 1):
        db.add(
            InvoiceLine(
                invoice_id=invoice.id,
                position=position,
                description=line.description,
                po_line_number=line.po_line_number,
                unit=line.unit,
                quantity=number(line.quantity),
                unit_price=number(line.unit_price),
                net_amount=number(line.net_amount),
                vat_rate=number(line.vat_rate),
            )
        )
