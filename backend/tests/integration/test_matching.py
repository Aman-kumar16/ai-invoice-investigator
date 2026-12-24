from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from invoice_investigator.db.session import engine
from invoice_investigator.jobs import intake
from invoice_investigator.main import app

from .helpers import BASE, REGISTER, ordered, submit


@pytest.mark.parametrize("case", ["DEV-PRICE-A", "DEV-PRICE-B"])
def test_twin_price_hold(client, case):
    # Both cases have identical discrepancies despite their different evidence.
    invoice = ordered(10)
    invoice.lines[0].unit_price = "120.00"
    invoice.net_total = invoice.lines[0].net_amount = "1200"
    invoice.vat_total = "228"
    invoice.gross_total = "1428"
    result = submit(client, invoice, BASE + "/samples/" + case)
    assert result["status"] == "hold"
    assert result["receipt_ids"] == ["GR-001"]
    (issue,) = result["issues"]
    assert (issue["kind"], issue["net_delta"]) == ("price_mismatch", "200.00")


def test_partial_history(client):
    # Only matched invoices consume quantity and each visitor has a private balance.
    assert submit(client, ordered(6))["status"] == "matched"
    invoice = ordered(5)
    invoice.invoice_number = "INV-B"
    (issue,) = submit(client, invoice)["issues"]
    assert (issue["kind"], issue["expected"]) == ("quantity_mismatch", "4")
    with TestClient(app) as visitor:
        assert submit(visitor, invoice)["status"] == "matched"
    remainder = ordered(4)
    remainder.invoice_number = "INV-C"
    assert submit(client, remainder)["status"] == "matched"


def test_receipt_limits(client):
    # Combining receipts still caps the quantity at the approved order.
    from invoice_investigator.db.models import Receipt

    with Session(engine()) as db, db.begin():
        first = db.scalar(select(Receipt))
        first.quantity = 3
        db.add(
            Receipt(
                receipt_id="GR-002",
                po_number="PO-001",
                line_number="1",
                received_date=first.received_date,
                quantity=4,
                unit="C62",
            )
        )
    result = submit(client, ordered(8))
    assert result["receipt_ids"] == ["GR-001", "GR-002"]
    assert result["issues"][0]["expected"] == "7"
    with Session(engine()) as db, db.begin():
        db.scalar(select(Receipt)).quantity = 20
    assert submit(client, ordered(11))["issues"][0]["expected"] == "10"


def test_missing_receipt(client):
    # No receipt is distinct from a short delivery.
    from invoice_investigator.db.models import Receipt

    with Session(engine()) as db, db.begin():
        db.delete(db.scalar(select(Receipt)))
    result = submit(client, ordered())
    assert result["status"] == "hold"
    assert result["issues"][0]["kind"] == "missing_receipt"


def test_split_line(client):
    # Multiple invoice rows cannot reuse the same receipt balance.
    invoice = ordered(6)
    invoice.lines.append(invoice.lines[0].model_copy())
    invoice.net_total, invoice.vat_total, invoice.gross_total = "1200", "228", "1428"
    (issue,) = submit(client, invoice)["issues"]
    assert (issue["kind"], issue["actual"]) == ("quantity_mismatch", "12")


@pytest.mark.parametrize(
    "field,value",
    [
        ("supplier_name", "Other"),
        ("buyer_name", "Different buyer"),
        ("invoice_date", "2026-11-30"),
        ("currency", "USD"),
        ("po_number", None),
        ("po_line_number", "9"),
        ("unit", "KG"),
        ("quantity", "0"),
        ("gross_total", "1"),
    ],
)
def test_unreliable_match(client, field, value):
    # Ambiguous input must never silently pass.
    invoice = ordered()
    setattr(invoice if hasattr(invoice, field) else invoice.lines[0], field, value)
    assert submit(client, invoice)["status"] == "review"


@pytest.mark.parametrize(
    ("name", "state", "issue"),
    [
        ("partial", "matched", None),
        ("over", "hold", "quantity_mismatch"),
        ("waiting", "hold", "missing_receipt"),
    ],
)
def test_matching_upload(client, name, state, issue):
    # Exercise the actual XML, supplier identification, worker and persisted API result.
    path = Path(__file__).parents[3] / "evals/datasets/development/inputs" / f"{name}.xml"
    response = client.post(REGISTER, files={"file": (path.name, path.read_bytes())})
    assert response.status_code == 202
    assert intake.process_one()
    match = client.get(REGISTER + "/" + response.json()["id"]).json()["matching"]
    assert match["status"] == state
    assert [item["kind"] for item in match["issues"]] == ([issue] if issue else [])
