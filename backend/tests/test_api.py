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

from invoice_investigator import worker
from invoice_investigator.db import (
    DemoSession,
    InvoiceLine,
    InvoiceRecord,
    Job,
    Supplier,
    engine,
    now,
)
from invoice_investigator.main import app
from invoice_investigator.schemas import InvoiceData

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
