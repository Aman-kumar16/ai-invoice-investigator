from datetime import date
from decimal import Decimal

import pytest

from invoice_investigator.db.models import InvoiceRecord, OrderLine, PurchaseOrder
from invoice_investigator.matching.updates import available_update, order_snapshot


def order(number):
    return PurchaseOrder(
        number=number,
        supplier_id="SUP-001",
        issued_date=date(2026, 12, 1),
        currency="EUR",
        status="approved",
        lines=[
            OrderLine(
                number="1",
                description="USB-C docking station",
                quantity=Decimal(10),
                unit_price=Decimal(100),
                unit="C62",
            )
        ],
    )


@pytest.mark.parametrize(
    "sample,number,issue,expected",
    [
        ("DEV-PRICE-A", "PO-001", "price_mismatch", "procurement"),
        ("DEV-PRICE-B", "PO-001", "price_mismatch", None),
        (None, "PO-001", "price_mismatch", None),
        (None, "PO-002", "missing_receipt", "receiving"),
        (None, "PO-001", "missing_receipt", None),
        ("DEV-PRICE-A", "PO-001", "quantity_mismatch", None),
    ],
)
def test_available_update(sample, number, issue, expected):
    # Only the matching demo scenario can receive its external response, once.
    invoice = InvoiceRecord(
        sample_id=sample,
        supplier_id="SUP-001",
        po_number=number,
        validation_status="hold",
        matching={
            "status": "hold",
            "po_number": number,
            "receipt_ids": [],
            "issues": [
                {
                    "kind": issue,
                    "line_number": "1",
                    "message": "Held",
                    "expected": None,
                    "actual": None,
                    "net_delta": None,
                }
            ],
        },
    )
    assert available_update(invoice) == expected
    invoice.demo_update = expected
    assert available_update(invoice) is None


def test_amendment_snapshot():
    # A procurement response sets a fixed price and leaves the shared order unchanged.
    original = order("PO-001")
    amended = order_snapshot(original, "procurement")
    assert amended.lines[0].unit_price == 120
    assert original.lines[0].unit_price == 100


def test_receipt_snapshot():
    # A second revalidation cannot duplicate the receipt or mutate the shared order.
    original = order("PO-002")
    received = order_snapshot(original, "receiving")
    repeated = order_snapshot(received, "receiving")
    (receipt,) = repeated.lines[0].receipts
    assert (receipt.receipt_id, receipt.quantity, receipt.unit) == ("GR-DEMO-002", 2, "C62")
    assert not original.lines[0].receipts
