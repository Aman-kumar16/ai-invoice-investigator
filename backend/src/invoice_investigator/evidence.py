"""Build a read-only evidence snapshot. No database or filesystem handles reach the model."""

import json
import os
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import InvoiceLine, InvoiceRecord, PurchaseOrder
from .schemas import Citation, MatchingResult

SAMPLES = {"DEV-PRICE-A", "DEV-PRICE-B"}


def sample_directory() -> Path:
    return Path(
        os.getenv(
            "SAMPLE_DIR", Path(__file__).resolve().parents[3] / "evals/datasets/development/inputs"
        )
    )


def correspondence(invoice: InvoiceRecord) -> list[Citation]:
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
    return [
        Citation(
            id=mail["document_id"],
            title=mail["subject"],
            text=f"{mail['date']} | {mail['sender_role']} | {mail['sender']} to {mail['recipient']}\n{mail['body']}",
        )
        for mail in case["supporting_documents"]
        if mail["type"] == "email" and invoice.po_number in mail["related_po_numbers"]
    ]


def snapshot(db: Session, invoice: InvoiceRecord) -> tuple[dict, dict[str, list[Citation]]]:
    match = MatchingResult.model_validate(invoice.matching)
    if match.status != "hold" or not invoice.po_number:
        raise ValueError("Held invoice required")
    order = db.get(PurchaseOrder, invoice.po_number)
    if not order or order.supplier_id != invoice.supplier_id:
        raise ValueError("No matching supplier order")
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
        .where(
            InvoiceRecord.session_id == invoice.session_id,
            InvoiceRecord.supplier_id == invoice.supplier_id,
            InvoiceRecord.po_number == order.number,
            InvoiceRecord.validation_status == "matched",
            InvoiceRecord.created_at < invoice.created_at,
        )
        .order_by(InvoiceRecord.created_at, InvoiceLine.position)
    )
    history: dict[str, list[str]] = {}
    for key, number, qty in prior:
        history.setdefault(key, []).append(
            f"{order.number} line {number}: {qty} previously matched."
        )
    return facts, {
        "order": [Citation(id=order.number, title="Purchase order", text="\n".join(details))],
        "receipts": [
            Citation(id=k, title="Goods receipt", text="\n".join(v)) for k, v in receipts.items()
        ],
        "history": [
            Citation(id=k, title="Prior invoice", text="\n".join(v)) for k, v in history.items()
        ],
        "correspondence": correspondence(invoice),
    }
