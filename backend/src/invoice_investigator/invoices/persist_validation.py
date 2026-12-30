"""Persist normalized extraction and its validation outcome atomically."""

import json
from datetime import date
from decimal import Decimal, localcontext

from sqlalchemy import Text, cast, literal, update
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session

from ..db.session import new_id
from ..db.v1.models import Invoice, InvoiceLine
from ..db.v1.states import ValidationStatus
from .schemas import InvoiceData, V1InvoiceData
from .units import canonical_unit
from .validation import validate


def decimal(value: str | None) -> Decimal | None:
    return Decimal(value) if value is not None else None


def persist(db: Session, invoice: Invoice, data: InvoiceData) -> None:
    invoice.invoice_number = data.invoice_number
    invoice.supplier_name = data.supplier_name
    invoice.supplier_vat_id = data.supplier_vat_id
    invoice.po_number = data.po_number
    invoice.currency = data.currency
    invoice.invoice_date = date.fromisoformat(data.invoice_date) if data.invoice_date else None
    invoice.due_date = date.fromisoformat(data.payment_due_date) if data.payment_due_date else None
    invoice.net_amount = decimal(data.net_total)
    invoice.tax_amount = decimal(data.vat_total)
    invoice.gross_amount = decimal(data.gross_total)

    warnings = []
    if data.adjustments_need_review:
        warnings.append("Ambiguous invoice adjustments require review.")
    charges = []
    amounts = []
    rates = data.charge_vat_rates if isinstance(data, V1InvoiceData) else []
    for index, charge in enumerate(data.charges):
        if charge.line_number or charge.reason is None or charge.amount is None:
            warnings.append(
                "An extracted charge is line-specific or missing its description or amount."
            )
            continue
        amount = Decimal(charge.amount)
        amounts.append((amount, decimal(rates[index]) if len(rates) == len(data.charges) else None))
        # PostgreSQL JSONB accepts exact numeric literals. Keep Decimal out of float conversion.
        charges.append(f'{{"description":{json.dumps(charge.reason)},"amount":{amount:f}}}')
    lines = [
        InvoiceLine(
            id=new_id(),
            invoice_id=invoice.id,
            po_line_reference=line.po_line_number,
            item_name=line.description,
            unit_of_measure=canonical_unit(line.unit),
            quantity=decimal(line.quantity),
            unit_price=decimal(line.unit_price),
            net_amount=decimal(line.net_amount),
            vat_rate=decimal(line.vat_rate),
        )
        for line in data.lines
    ]
    with localcontext() as context:
        context.prec = 64
        results = validate(db, invoice, lines, amounts, warnings)
    invoice.validation_results = results
    invoice.validation_status = (
        ValidationStatus.EXCEPTION
        if any(check["status"] == "failed" for check in results)
        else ValidationStatus.MATCHED
    )
    db.flush()
    db.execute(
        update(Invoice)
        .where(Invoice.id == invoice.id)
        .values(additional_charges=cast(literal("[" + ",".join(charges) + "]", Text), JSONB))
    )
    db.add_all(lines)
