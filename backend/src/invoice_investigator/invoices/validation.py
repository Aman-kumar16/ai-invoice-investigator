"""Deterministic reconciliation of extracted invoice claims with V1 procurement."""

import re
import unicodedata
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.v1.models import Invoice, InvoiceLine, PurchaseOrder, Supplier
from ..db.v1.states import ValidationStatus
from .billing import reservations
from .units import canonical_unit

ZERO = Decimal(0)


def money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def item_words(value: str) -> list[str]:
    words = re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", value).casefold())
    return sorted(word for word in words if word not in {"a", "an", "the"})


def validate(
    db: Session,
    invoice: Invoice,
    lines: list[InvoiceLine],
    charges: list[tuple[Decimal, Decimal | None]],
    warnings: list[str],
) -> list[dict]:
    findings: list[dict] = []

    def check(code, passed, message, *, line=None, expected=None, actual=None, **refs):
        result = {
            "check": code,
            "status": "skipped" if passed is None else "passed" if passed else "failed",
            "message": message,
            **refs,
        }
        if line is not None:
            result["invoice_line_id"] = line.id
            if line.purchase_order_line_id is not None:
                result["purchase_order_line_id"] = line.purchase_order_line_id
        if expected is not None:
            result["expected"] = str(expected)
        if actual is not None:
            result["actual"] = str(actual)
        findings.append(result)

    def compare(code, expected, actual, *, line=None, **refs):
        available = expected is not None and actual is not None
        check(
            code,
            expected == actual if available else None,
            f"Checked {code.replace('_', ' ')}." if available else "Required values unavailable.",
            line=line,
            expected=expected,
            actual=actual,
            **refs,
        )

    for field in (
        "invoice_number",
        "invoice_date",
        "supplier_name",
        "currency",
        "net_amount",
        "tax_amount",
        "gross_amount",
    ):
        check(
            field,
            getattr(invoice, field) is not None,
            f"Invoice requires {field.replace('_', ' ')}.",
        )
    for warning in warnings:
        check("extraction_warning", False, warning)

    supplier = None
    if invoice.supplier_vat_id:
        supplier = db.scalar(select(Supplier).where(Supplier.vat_id == invoice.supplier_vat_id))
    invoice.supplier_id = supplier.id if supplier else None
    check(
        "supplier_vat_id",
        supplier is not None,
        "Supplier must have an exact VAT ID match.",
        actual=invoice.supplier_vat_id,
        supplier_id=invoice.supplier_id,
    )

    order = None
    if invoice.po_number:
        order = db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_number == invoice.po_number))
    check(
        "purchase_order",
        order is not None,
        "Purchase order reference must exist.",
        actual=invoice.po_number,
    )
    owns_order = (order.supplier_id == supplier.id) if order and supplier else None
    check(
        "purchase_order_ownership",
        owns_order,
        "The order must belong to the verified supplier.",
        expected=supplier.id if supplier else None,
        actual=order.supplier_id if order else None,
    )
    if not owns_order:
        order = None
    invoice.purchase_order_id = order.id if order else None
    compare("currency_match", order.currency if order else None, invoice.currency)

    original = None
    if supplier and invoice.invoice_number:
        original = db.scalar(
            select(Invoice)
            .where(
                Invoice.session_id == invoice.session_id,
                Invoice.id != invoice.id,
                Invoice.supplier_id == supplier.id,
                Invoice.invoice_number == invoice.invoice_number,
                Invoice.validation_status.in_(
                    (ValidationStatus.MATCHED, ValidationStatus.EXCEPTION)
                ),
            )
            .order_by(Invoice.created_at, Invoice.id)
            .limit(1)
        )
    check(
        "duplicate_invoice",
        original is None if supplier and invoice.invoice_number else None,
        "Invoice number must be unique for the verified supplier in this session.",
        **(
            {
                "original_invoice_id": original.id,
                "original_validation_status": original.validation_status,
                "original_approval_status": original.approval_status,
            }
            if original
            else {}
        ),
    )

    order_lines = {part.line_reference: part for part in order.lines} if order else {}
    prior = defaultdict(list)
    if order:
        for line_id, quantity, id_, number, approval in reservations(db, invoice):
            prior[line_id].append(
                {
                    "invoice_id": id_,
                    "invoice_number": number,
                    "approval_status": approval,
                    "quantity": str(quantity),
                }
            )
    current: dict[str, Decimal] = defaultdict(Decimal)
    for line in lines:
        part = order_lines.get(line.po_line_reference or "")
        if (
            part is not None
            and line.quantity is not None
            and line.quantity > ZERO
            and canonical_unit(line.unit_of_measure) == canonical_unit(part.unit_of_measure)
        ):
            current[part.line_reference] += line.quantity

    check("invoice_lines", bool(lines), "At least one invoice item line is required.")
    for line in lines:
        for field in (
            "po_line_reference",
            "item_name",
            "quantity",
            "unit_of_measure",
            "unit_price",
            "net_amount",
            "vat_rate",
        ):
            check(
                f"line_{field}_present",
                getattr(line, field) is not None,
                f"Invoice line requires {field.replace('_', ' ')}.",
                line=line,
            )
        part = order_lines.get(line.po_line_reference or "")
        line.purchase_order_line_id = part.id if part else None
        check(
            "purchase_order_line",
            part is not None if order else None,
            "Line reference must exist on the verified order.",
            line=line,
            actual=line.po_line_reference,
        )
        check(
            "item_match",
            item_words(line.item_name) == item_words(part.item_name)
            if part and line.item_name
            else None,
            "Compare normalized item words.",
            line=line,
            expected=part.item_name if part else None,
            actual=line.item_name,
        )
        expected_unit = canonical_unit(part.unit_of_measure) if part else None
        actual_unit = canonical_unit(line.unit_of_measure)
        compare(
            "unit_of_measure_match",
            expected_unit,
            actual_unit,
            line=line,
        )
        units_match = expected_unit is not None and actual_unit == expected_unit
        comparable_price = units_match and order is not None and order.currency == invoice.currency
        compare(
            "unit_price",
            part.unit_price if part and comparable_price else None,
            line.unit_price,
            line=line,
        )
        valid_quantity = line.quantity is not None and line.quantity > ZERO
        check(
            "positive_quantity",
            valid_quantity if line.quantity is not None else None,
            "Billed quantity must be positive.",
            line=line,
            actual=line.quantity,
        )
        subtotal = (
            money(line.quantity * line.unit_price)
            if (line.quantity is not None and line.unit_price is not None)
            else None
        )
        compare(
            "line_net",
            subtotal,
            money(line.net_amount) if line.net_amount is not None else None,
            line=line,
        )
        for code, limit in (
            ("ordered_quantity", part.quantity if part else None),
            (
                "received_quantity",
                sum((receipt.received_quantity for receipt in part.receipts), ZERO)
                if part
                else None,
            ),
        ):
            previous = prior[part.id] if part else []
            # A duplicate is excluded from cumulative billing, since it is ineligible for approval.
            bill = (
                (
                    current[part.line_reference]
                    + sum((Decimal(record["quantity"]) for record in previous), ZERO)
                )
                if part and valid_quantity and units_match and original is None
                else None
            )
            check(
                code,
                bill <= limit if bill is not None and limit is not None else None,
                "Cumulative billed quantity must fit available quantity."
                if original is None
                else "Duplicate invoice is excluded from cumulative billing.",
                line=line,
                expected=limit,
                actual=bill,
                prior_invoices=previous,
            )

    net = invoice.net_amount
    tax = invoice.tax_amount
    gross = invoice.gross_amount
    charge_total = sum((amount for amount, _ in charges), ZERO)
    check(
        "unexpected_charges",
        not charges,
        "Unexpected invoice-level charges require review.",
        actual=charge_total if charges else None,
    )
    line_amounts = [line.net_amount for line in lines if line.net_amount is not None]
    compare(
        "invoice_net",
        money(sum(line_amounts, ZERO) + charge_total)
        if lines and len(line_amounts) == len(lines)
        else None,
        money(net) if net is not None else None,
    )
    compare(
        "invoice_gross",
        money(net + tax) if net is not None and tax is not None else None,
        money(gross) if gross is not None else None,
    )
    tax_by_rate: dict[Decimal, Decimal] = defaultdict(Decimal)
    tax_known = bool(lines)
    for line in lines:
        if line.net_amount is None or line.vat_rate is None:
            tax_known = False
            continue
        tax_by_rate[line.vat_rate] += line.net_amount
    for amount, rate in charges:
        if rate is not None:
            tax_by_rate[rate] += amount
    if any(rate is None for _, rate in charges):
        check("invoice_tax", None, "Invoice-level charge tax treatment is unspecified.", actual=tax)
    else:
        compare(
            "invoice_tax",
            sum((money(base * rate / 100) for rate, base in tax_by_rate.items()), ZERO)
            if tax_known
            else None,
            money(tax) if tax is not None else None,
        )
    return findings
