"""Explain checks that can be verified without a model or a valid purchase order."""

from ..db.models import InvoiceRecord
from ..matching.schemas import MatchingResult
from .schemas import Citation, Findings


def local_findings(invoice: InvoiceRecord, match: MatchingResult) -> Findings:
    kinds = {issue.kind for issue in match.issues}
    steps = []
    citations = [
        Citation(
            id=invoice.id,
            title="Invoice as submitted",
            text=f"Invoice {invoice.invoice_number or 'unknown'}, order {invoice.po_number or 'not supplied'}.",
        )
    ]
    if "duplicate_invoice" in kinds:
        steps.append("Compare both documents and reject the repeat only if confirmed.")
        for issue in match.issues:
            if issue.kind == "duplicate_invoice" and issue.related_invoice_id:
                citations.append(
                    Citation(
                        id=issue.related_invoice_id,
                        title="Possible earlier invoice",
                        text="The supplier and invoice number matched when this invoice was checked.",
                    )
                )
    if "invalid_order" in kinds:
        steps.append(
            "Ask procurement to verify the order or request a corrected reference from the supplier."
        )
    if "unexpected_charge" in kinds:
        steps.append(
            "Check the fee against the contract with procurement and request a correction if unsupported."
        )
    if kinds - {"invalid_order", "unexpected_charge", "duplicate_invoice"}:
        steps.append("Review the other discrepancies in the match before making a decision.")
    return Findings(
        cause=" ".join(dict.fromkeys(i.message for i in match.issues if i.kind != "review")),
        recommendation=" ".join(steps),
        uncertain=True,
        gaps=["The recorded discrepancies require human confirmation."],
        citations=citations,
    )
