"""Build a read-only evidence snapshot. No database or filesystem handles reach the model."""

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import InvoiceLine, InvoiceRecord, PurchaseOrder
from ..matching.schemas import MatchingResult
from ..matching.service import billed_invoices
from ..matching.updates import order_snapshot
from ..samples import SAMPLES, sample_directory
from .schemas import Citation


def case_documents(invoice: InvoiceRecord) -> list[dict]:
    # Only the server-assigned case can select mail. Upload names and model arguments cannot.
    if invoice.sample_id not in SAMPLES:
        return []
    path = sample_directory() / f"{invoice.sample_id}.json"
    try:
        case = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if case.get("case_id") != invoice.sample_id or not any(
        p["po_number"] == invoice.po_number and p["supplier_id"] == invoice.supplier_id
        for p in case["purchase_orders"]
    ):
        return []
    return case["supporting_documents"]


def correspondence(invoice: InvoiceRecord, documents: list[dict]) -> list[Citation]:
    return [
        Citation(
            id=mail["document_id"],
            title=mail["subject"],
            text=f"{mail['date']} | {mail['sender_role']} | {mail['sender']} to {mail['recipient']}\n{mail['body']}",
        )
        for mail in documents
        if mail["type"] == "email" and invoice.po_number in mail["related_po_numbers"]
    ]


def snapshot(db: Session, invoice: InvoiceRecord) -> tuple[dict, dict[str, list[Citation]]]:
    match = MatchingResult.model_validate(invoice.matching)
    if match.status != "hold" or not invoice.po_number:
        raise ValueError("Held invoice required")
    order = db.get(PurchaseOrder, invoice.po_number)
    if not order or order.supplier_id != invoice.supplier_id:
        raise ValueError("No matching supplier order")
    order = order_snapshot(order, invoice.demo_update)
    facts = {
        "invoice_number": invoice.invoice_number,
        "currency": invoice.currency,
        "po_number": invoice.po_number,
        "issues": [issue.model_dump() for issue in match.issues],
    }
    details = [f"{order.issued_date} | {order.status} | {order.supplier_id}"]
    receipts: dict[str, list[str]] = {}
    for line in order.lines:
        details.append(
            f"Line {line.number}: {line.description}, {line.quantity:f} {line.unit} at {order.currency} {line.unit_price:f} each."
        )
        for receipt in line.receipts:
            if receipt.receipt_id in match.receipt_ids:
                receipts.setdefault(receipt.receipt_id, []).append(
                    f"{receipt.received_date} | {order.number} line {line.number}: {receipt.quantity:f} {receipt.unit} received."
                )
    prior = db.execute(
        select(InvoiceRecord.id, InvoiceLine.po_line_number, InvoiceLine.quantity)
        .join(InvoiceLine)
        .where(*billed_invoices(invoice))
        .order_by(InvoiceRecord.created_at, InvoiceLine.position)
    )
    history: dict[str, list[str]] = {}
    for key, number, qty in prior:
        history.setdefault(key, []).append(
            f"{order.number} line {number}: {qty} previously matched."
        )
    documents = case_documents(invoice)
    catalog = [
        Citation(id=d["document_id"], title=d["subject"], text=json.dumps(d, ensure_ascii=False))
        for d in documents
        if d.get("supplier_id") == invoice.supplier_id
        and (not d.get("related_po_numbers") or invoice.po_number in d["related_po_numbers"])
    ]
    return facts, {
        "order": [Citation(id=order.number, title="Purchase order", text="\n".join(details))],
        "receipts": [
            Citation(id=k, title="Goods receipt", text="\n".join(v)) for k, v in receipts.items()
        ],
        "history": [
            Citation(id=k, title="Prior invoice", text="\n".join(v)) for k, v in history.items()
        ],
        "correspondence": correspondence(invoice, documents),
        **({"catalog": catalog} if catalog else {}),
    }
