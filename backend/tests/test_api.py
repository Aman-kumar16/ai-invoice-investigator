import os
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import event, func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from invoice_investigator import investigation_jobs, worker
from invoice_investigator.db import (
    DemoSession,
    InvestigationRecord,
    InvoiceLine,
    InvoiceRecord,
    Job,
    Supplier,
    engine,
    now,
)
from invoice_investigator.main import app
from invoice_investigator.schemas import Findings, InvoiceData

BASE = "/api/v1"
SAMPLE = BASE + "/samples/DEV-PRICE-A"
REGISTER = BASE + "/invoices"


@pytest.fixture
def client(tmp_path, monkeypatch):
    # An explicit Postgres test URL opts in to testing each case in a private schema.
    database = os.getenv("TEST_DATABASE_URL")
    schema = "test_" + uuid4().hex
    if database:
        url = make_url(database).update_query_dict({"options": f"-csearch_path={schema}"})
        monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    else:
        monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path.as_posix()}/intake.sqlite")
    monkeypatch.setenv("SECURE_COOKIES", "false")
    engine.cache_clear()
    if database:
        with engine().begin() as connection:
            connection.execute(CreateSchema(schema))
        engine().dispose()
    else:

        @event.listens_for(engine(), "connect")
        def enforce_cascades(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")

    try:
        # Exercise the actual migration for every case.
        command.upgrade(Config(str(Path(__file__).parents[1] / "alembic.ini")), "head")
        with TestClient(app) as visitor:
            yield visitor
    finally:
        if database:
            with engine().begin() as connection:
                connection.execute(DropSchema(schema, cascade=True))
        engine().dispose()
        engine.cache_clear()


def extracted():
    return InvoiceData(
        invoice_number="INV-A",
        invoice_date="2026-01-03",
        supplier_name="demo TECHNIK GmbH",
        supplier_vat_id=None,
        buyer_name="Buyer",
        po_number="P-1",
        currency="EUR",
        payment_due_date=None,
        net_total="100.00",
        vat_total="19",
        gross_total="119",
        lines=[
            {
                "description": "Item",
                "quantity": "1",
                "unit": "C62",
                "unit_price": "100",
                "net_amount": "100",
                "vat_rate": "19",
                "po_line_number": "1",
            }
        ],
    )


def test_intake(client, monkeypatch):
    # Processing persists structured fields and returns them only to the same visitor.
    monkeypatch.setattr(worker, "extract", lambda *_: extracted())
    response = client.post(SAMPLE)
    assert response.status_code == 202
    assert response.json()["status"] == "queued"
    assert "HttpOnly" in response.headers["set-cookie"]
    url = REGISTER + "/" + response.json()["id"]
    assert worker.process_one()
    assert not worker.process_one()
    invoice = client.get(url).json()
    assert invoice["supplier_id"] == "SUP-001"
    assert invoice["status"] == "completed"
    assert invoice["data"]["lines"][0]["unit_price"] == "100"
    assert client.get(REGISTER).json() == [invoice]
    with Session(engine()) as db:
        assert db.scalar(select(InvoiceLine)).net_amount == 100
    with TestClient(app) as other:
        assert other.get(REGISTER).json() == []
        assert other.get(url).status_code == 404


def test_expiration(client, monkeypatch):
    # Expired sessions immediately lose access, then cascade-delete all private records.
    monkeypatch.setattr(worker, "extract", lambda *_: extracted())
    client.post(SAMPLE)
    assert worker.process_one()
    with Session(engine()) as db, db.begin():
        db.scalar(select(DemoSession)).expires_at = now() - timedelta(seconds=1)
    assert client.get(REGISTER).json() == []
    worker.cleanup()
    with Session(engine()) as db:
        for table in (InvoiceRecord, Job, InvoiceLine):
            assert db.scalar(select(func.count()).select_from(table)) == 0
        assert db.get(Supplier, "SUP-001")


def test_upload(client):
    # Invalid files are rejected before storage, malformed XML fails in the worker.
    for name, content, status in [
        ("bad.pdf", b"bogus", 415),
        ("bad.zip", b"%PDF-1.6", 415),
        ("large.xml", b"<" + bytes(5 * 1024**2), 413),
        ("invoice.xml", b"<broken>", 202),
    ]:
        assert client.post(REGISTER, files={"file": (name, content)}).status_code == status
    assert client.post(BASE + "/samples/unknown").status_code == 404
    assert worker.process_one()
    invoices = client.get(REGISTER).json()
    assert len(invoices) == 1
    assert invoices[0]["status"] == "failed"
    assert invoices[0]["error"]


def expire_lease():
    with Session(engine()) as db, db.begin():
        db.scalar(select(Job)).available_at = now() - timedelta(seconds=1)


def test_late_response(client):
    # Stale and duplicate completions cannot replace another worker's result.
    client.post(SAMPLE)
    first = worker.claim()
    assert worker.claim() is None
    expire_lease()
    second = worker.claim()
    worker.finish(first, error="late")
    worker.finish(second, data=extracted())
    worker.finish(second, error="duplicate")
    assert client.get(REGISTER).json()[0]["status"] == "completed"


def test_retries(client, monkeypatch):
    # Retry only temporary failures and stop at the attempt budget.
    def transient(*_):
        raise worker.TransientExtractionError("Service unavailable")

    monkeypatch.setattr(worker, "extract", transient)
    client.post(SAMPLE)
    for _ in range(worker.MAX_ATTEMPTS):
        assert worker.process_one()
        assert not worker.process_one()
        expire_lease()
    assert not worker.process_one()
    assert client.get(REGISTER).json()[0]["status"] == "failed"


def test_ambiguous_supplier(client):
    # Matching must abstain if a name identifies multiple suppliers.
    with Session(engine()) as db, db.begin():
        db.add(Supplier(id="other", name="Demo Technik GmbH"))
        assert worker.identify_supplier(db, extracted()) is None


def submit(visitor, data, sample=SAMPLE):
    response = visitor.post(sample)
    assert response.status_code == 202
    assert response.json()["matching"] is None
    worker.finish(worker.claim(), data=data)
    return visitor.get(REGISTER + "/" + response.json()["id"]).json()["matching"]


def ordered(count=1):
    invoice = extracted()
    invoice.po_number = "PO-001"
    invoice.buyer_name = "Demo Einkauf GmbH"
    invoice.invoice_date = "2026-12-10"
    invoice.lines[0].description = "USB-C docking station"
    invoice.lines[0].quantity = str(count)
    invoice.net_total = invoice.lines[0].net_amount = str(count * 100)
    invoice.vat_total = str(count * 19)
    invoice.gross_total = str(count * 119)
    return invoice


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
    from invoice_investigator.db import Receipt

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
    from invoice_investigator.db import Receipt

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
    path = Path(__file__).parents[2] / "evals/datasets/development/inputs" / f"{name}.xml"
    response = client.post(REGISTER, files={"file": (path.name, path.read_bytes())})
    assert response.status_code == 202
    assert worker.process_one()
    match = client.get(REGISTER + "/" + response.json()["id"]).json()["matching"]
    assert match["status"] == state
    assert [item["kind"] for item in match["issues"]] == ([issue] if issue else [])


def held_invoice(client, case="DEV-PRICE-A"):
    invoice = ordered(10)
    invoice.lines[0].unit_price = "120"
    invoice.net_total = invoice.lines[0].net_amount = "1200"
    invoice.vat_total = "228"
    invoice.gross_total = "1428"
    if case:
        response = client.post(BASE + "/samples/" + case)
    else:
        response = client.post(
            REGISTER, files={"file": ("DEV-PRICE-A.pdf", b"%PDF-1.7", "application/pdf")}
        )
    worker.finish(worker.claim(), data=invoice)
    return REGISTER + "/" + response.json()["id"]


@pytest.mark.parametrize("case", ["DEV-PRICE-A", "DEV-PRICE-B", None])
def test_scoped_investigation(client, monkeypatch, case):
    # Only the server-assigned case controls retrieval, even if a filename matches.
    path = held_invoice(client, case)
    endpoint = path + "/investigate"
    with TestClient(app) as stranger:
        assert stranger.post(endpoint).status_code == 404
    assert client.get(path).json()["investigation"] is None
    assert client.post(endpoint).status_code == 202
    assert client.post(endpoint).json()["investigation"]["status"] == "queued"
    reads = []

    def fake(facts, evidence):
        reads.append((facts, evidence))
        return Findings(
            cause="Unclear",
            recommendation="Review",
            uncertain=True,
            gaps=["Verify"],
            citations=evidence["order"],
        )

    monkeypatch.setattr(investigation_jobs, "investigate", fake)
    assert investigation_jobs.process_one()
    assert not investigation_jobs.process_one()
    ((facts, records),) = reads
    assert facts["issues"][0]["net_delta"] == "200.00"
    assert [r.id for r in records["correspondence"]] == (["EMAIL-" + case[-1]] if case else [])
    assert [r.id for r in records["receipts"]] == ["GR-001"]
    row = client.post(endpoint).json()
    assert row["status"] == "completed" and row["matching"]["status"] == "hold"
    assert row["investigation"]["result"]["citations"][0]["id"] == "PO-001"
    assert not investigation_jobs.process_one()
    with Session(engine()) as db, db.begin():
        db.scalar(select(DemoSession)).expires_at = now() - timedelta(seconds=1)
    worker.cleanup()
    with Session(engine()) as db:
        assert db.scalar(select(InvestigationRecord)) is None


def test_investigation_eligibility(client):
    # Pending and matched invoices cannot start paid investigations.
    path = REGISTER + "/" + client.post(SAMPLE).json()["id"] + "/investigate"
    assert client.post(path).status_code == 409
    worker.finish(worker.claim(), data=ordered())
    assert client.post(path).status_code == 409


def test_investigation_failure(client, monkeypatch):
    # Failures do not leak provider messages, change the hold or trigger a paid retry.
    path = held_invoice(client)
    client.post(path + "/investigate")

    def unavailable(*_):
        raise RuntimeError("private response body")

    monkeypatch.setattr(investigation_jobs, "investigate", unavailable)
    assert investigation_jobs.process_one()
    row = client.get(path).json()
    assert row["investigation"]["status"] == "failed"
    assert "private" not in row["investigation"]["error"]
    assert row["matching"]["status"] == "hold"
    assert not investigation_jobs.process_one()


def test_stalled_investigation(client):
    # Abandoned requests expire and a late provider response cannot replace the failure.
    path = held_invoice(client)
    client.post(path + "/investigate")
    key = investigation_jobs.claim()
    assert key and investigation_jobs.claim() is None
    with Session(engine()) as db, db.begin():
        db.get(InvestigationRecord, key).started_at = now() - timedelta(minutes=6)
    worker.cleanup()
    investigation_jobs.finish(
        key, Findings(cause="late", recommendation="Review", uncertain=True, gaps=[], citations=[])
    )
    assert client.get(path).json()["investigation"]["status"] == "failed"


def test_investigation_history(client, monkeypatch):
    # Another session's matched invoice never appears in history.
    submit(client, ordered(6))
    with TestClient(app) as stranger:
        submit(stranger, ordered(3))
    submit(client, ordered(5))
    held = next(row for row in client.get(REGISTER).json() if row["matching"]["status"] == "hold")
    client.post(REGISTER + "/" + held["id"] + "/investigate")
    seen = []

    def check(facts, evidence):
        seen.extend(evidence["history"])
        return Findings(
            cause="Check history", recommendation="Review", uncertain=True, gaps=[], citations=[]
        )

    monkeypatch.setattr(investigation_jobs, "investigate", check)
    assert investigation_jobs.process_one()
    assert len(seen) == 1 and "6.00000000" in seen[0].text
