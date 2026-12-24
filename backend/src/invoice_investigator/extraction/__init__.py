"""One format-independent invoice extraction and review interface."""

from decimal import Decimal
from pathlib import Path

from ..invoices.schemas import InvoiceData
from .errors import ExtractionError, TransientExtractionError
from .pdf import parse_pdf
from .xml import parse_xml

__all__ = ["ExtractionError", "TransientExtractionError", "extract", "validate_invoice"]


def extract(content: bytes, filename: str) -> InvoiceData:
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf" and content.startswith(b"%PDF-"):
        data = parse_pdf(content)
    elif suffix == ".xml":
        data = parse_xml(content)
    else:
        raise ExtractionError("Expected a PDF or XML invoice.")
    if not (data.invoice_number or data.supplier_name or data.lines):
        raise ExtractionError("No recognizable invoice fields were found.")
    if len(data.lines) > 500:
        raise ExtractionError("Invoices are limited to 500 lines.")
    if len(data.charges) > 500:
        raise ExtractionError("Invoices are limited to 500 charges.")
    return data


def validate_invoice(data: InvoiceData) -> list[str]:
    warnings = []
    for field in (
        "invoice_number",
        "invoice_date",
        "supplier_name",
        "buyer_name",
        "po_number",
        "currency",
        "net_total",
        "vat_total",
        "gross_total",
    ):
        if not getattr(data, field):
            warnings.append(f"Missing or invalid {field.replace('_', ' ')}.")
    if data.adjustments_need_review or any(
        not charge.amount or Decimal(charge.amount) <= 0 for charge in data.charges
    ):
        warnings.append("Check allowances and missing or inconsistent charge details.")
    if not data.lines:
        warnings.append("No invoice lines found.")
    if any(
        not all(
            (
                line.description,
                line.quantity,
                line.unit,
                line.unit_price,
                line.net_amount,
                line.vat_rate,
            )
        )
        for line in data.lines
    ):
        warnings.append("Some invoice line fields are missing or invalid.")
    if (
        data.net_total
        and data.vat_total
        and data.gross_total
        and Decimal(data.net_total) + Decimal(data.vat_total) != Decimal(data.gross_total)
    ):
        warnings.append("Net total plus VAT differs from the gross total.")
    return warnings
