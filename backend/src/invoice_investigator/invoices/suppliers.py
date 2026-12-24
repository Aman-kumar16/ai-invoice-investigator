"""Identify a unique supplier using VAT ID or normalized name."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import Supplier
from .schemas import InvoiceData


def normalize(value: str) -> str:
    return " ".join(value.casefold().split())


def identify_supplier(db: Session, data: InvoiceData) -> str | None:
    if not data.supplier_name and not data.supplier_vat_id:
        return None
    # A name alone is useful in this small demo, but ambiguity must remain visible.
    matches = []
    for supplier in db.scalars(select(Supplier)):
        if data.supplier_vat_id and supplier.vat_id:
            if normalize(data.supplier_vat_id) == normalize(supplier.vat_id):
                return supplier.id
        elif data.supplier_name and normalize(supplier.name) == normalize(data.supplier_name):
            matches.append(supplier.id)
    return matches[0] if len(matches) == 1 else None
