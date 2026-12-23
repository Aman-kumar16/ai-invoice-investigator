"""Exact three-way matching against approved demo procurement records."""

from collections import defaultdict
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import InvoiceLine, InvoiceRecord, PurchaseOrder
from .schemas import InvoiceData, MatchingResult, MatchIssue


def review(message: str, line: str | None = None) -> MatchIssue:
    return MatchIssue(
        kind="review", line_number=line, message=message, expected=None, actual=None, net_delta=None
    )


def amount(value: Decimal) -> str:
    text = format(value, "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def compare(
    data: InvoiceData, order: PurchaseOrder, billed: dict[str, Decimal], warnings: list[str]
) -> MatchingResult:
    issues: list[MatchIssue] = []
    receipt_ids: set[str] = set()
    lines = {line.number: line for line in order.lines}
    quantities: dict[str, Decimal] = defaultdict(Decimal)
    net = Decimal(0)
    if warnings or not data.lines:
        issues.append(review("Resolve extraction warnings before accepting this match."))
    if data.buyer_name and data.buyer_name.casefold() != "demo einkauf gmbh":
        issues.append(review("Confirm the invoice belongs to the demo buyer."))
    if data.invoice_date and data.invoice_date < order.issued_date.isoformat():
        issues.append(review("The invoice predates the purchase order."))
    for item in data.lines:
        number = item.po_line_number
        if not number or number not in lines:
            issues.append(review("No exact purchase order line reference.", number))
            continue
        line = lines[number]
        if item.unit != line.unit:
            issues.append(review("Invoice and order units cannot be compared.", number))
            continue
        if item.description and item.description.casefold() != line.description.casefold():
            issues.append(review("Confirm the item description against the order.", number))
        if (
            not item.quantity
            or Decimal(item.quantity) <= 0
            or not item.unit_price
            or Decimal(item.unit_price) < 0
        ):
            issues.append(review("Check quantity and unit price.", number))
            continue
        qty = Decimal(item.quantity)
        price = Decimal(item.unit_price)
        quantities[number] += qty
        net += qty * price
        if not item.net_amount or Decimal(item.net_amount) != qty * price:
            issues.append(review("Line amount differs from quantity times unit price.", number))
        if price != line.unit_price:
            issues.append(
                MatchIssue(
                    kind="price_mismatch",
                    line_number=number,
                    message="Invoiced unit price differs from the purchase order.",
                    expected=amount(line.unit_price),
                    actual=item.unit_price,
                    net_delta=f"{(price - line.unit_price) * qty:.2f}",
                )
            )
    if data.net_total and len(quantities) and net != Decimal(data.net_total):
        issues.append(review("Check the net total and any adjustments."))
    for number, requested in quantities.items():
        line = lines[number]
        receipt_ids.update(r.receipt_id for r in line.receipts)
        if not line.receipts:
            issues.append(
                MatchIssue(
                    kind="missing_receipt",
                    line_number=number,
                    message="No goods receipt recorded for this order line.",
                    expected=None,
                    actual=amount(requested),
                    net_delta=None,
                )
            )
            continue
        if any(r.unit != line.unit for r in line.receipts):
            issues.append(review("Receipt and order units cannot be compared.", number))
            continue
        received = sum((r.quantity for r in line.receipts), Decimal(0))
        prior = billed.get(number, Decimal(0))
        available = max(Decimal(0), min(received, line.quantity) - prior)
        if requested > available:
            issues.append(
                MatchIssue(
                    kind="quantity_mismatch",
                    line_number=number,
                    message=f"Exceeds remaining quantity. Ordered {amount(line.quantity)}, received {amount(received)}, previously matched {amount(prior)}.",
                    expected=amount(available),
                    actual=amount(requested),
                    net_delta=None,
                )
            )
    result = MatchingResult(
        status="matched", po_number=order.number, receipt_ids=sorted(receipt_ids), issues=issues
    )
    if issues:
        result.status = "hold" if any(i.kind != "review" for i in issues) else "review"
    return result


def match_invoice(db: Session, invoice: InvoiceRecord, data: InvoiceData) -> MatchingResult:
    # Serialize same-order matches so concurrent jobs cannot spend the same quantity.
    order = db.scalar(
        select(PurchaseOrder)
        .where(
            PurchaseOrder.number == data.po_number,
            PurchaseOrder.supplier_id == invoice.supplier_id,
            PurchaseOrder.status == "approved",
        )
        .with_for_update()
    )
    if not order or order.currency != data.currency:
        reason = (
            "No approved order for this supplier and reference."
            if not order
            else "Check the invoice and order currencies."
        )
        return MatchingResult(
            status="review", po_number=data.po_number, receipt_ids=[], issues=[review(reason)]
        )
    history = db.execute(
        select(InvoiceLine.po_line_number, InvoiceLine.quantity)
        .join(InvoiceRecord)
        .where(
            InvoiceRecord.session_id == invoice.session_id,
            InvoiceRecord.po_number == order.number,
            InvoiceRecord.id != invoice.id,
            InvoiceRecord.validation_status == "matched",
        )
    )
    billed: dict[str, Decimal] = defaultdict(Decimal)
    for number, quantity in history:
        if number and quantity:
            billed[number] += quantity
    return compare(data, order, billed, invoice.warnings)
