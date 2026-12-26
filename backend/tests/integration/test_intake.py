from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from invoice_investigator import worker
from invoice_investigator.db.models import (
    DemoSession,
    InvoiceLine,
    InvoiceRecord,
    Job,
    Supplier,
)
from invoice_investigator.db.session import engine, now
from invoice_investigator.invoices.suppliers import identify_supplier
from invoice_investigator.jobs import intake
from invoice_investigator.main import app

from .helpers import BASE, REGISTER, SAMPLE, extracted


def test_intake(client, monkeypatch):
    # Processing persists structured fields and returns them only to the same visitor.
    monkeypatch.setattr(intake, "extract", lambda *_: extracted())
    response = client.post(SAMPLE)
    assert response.status_code == 202
    assert response.json()["status"] == "queued"
    assert "HttpOnly" in response.headers["set-cookie"]
    url = REGISTER + "/" + response.json()["id"]
    assert intake.process_one()
    assert not intake.process_one()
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
    monkeypatch.setattr(intake, "extract", lambda *_: extracted())
    client.post(SAMPLE)
    assert intake.process_one()
    with Session(engine()) as db, db.begin():
        db.scalar(select(DemoSession)).expires_at = now() - timedelta(seconds=1)
    assert client.get(REGISTER).json() == []
    worker.cleanup()
    with Session(engine()) as db:
        for table in (InvoiceRecord, Job, InvoiceLine):
            assert db.scalar(select(func.count()).select_from(table)) == 0
        assert db.get(Supplier, "SUP-001")


def test_upload(client):
    # Invalid files are rejected before storage, malformed XML fails in the intake.
    for name, content, status in [
        ("bad.pdf", b"bogus", 415),
        ("bad.zip", b"%PDF-1.6", 415),
        ("large.xml", b"<" + bytes(5 * 1024**2), 413),
        ("invoice.xml", b"<broken>", 202),
    ]:
        assert client.post(REGISTER, files={"file": (name, content)}).status_code == status
    assert client.post(BASE + "/samples/unknown").status_code == 404
    assert intake.process_one()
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
    first = intake.claim()
    assert intake.claim() is None
    expire_lease()
    second = intake.claim()
    intake.finish(first, error="late")
    intake.finish(second, data=extracted())
    intake.finish(second, error="duplicate")
    assert client.get(REGISTER).json()[0]["status"] == "completed"


def test_retries(client, monkeypatch):
    # Retry only temporary failures and stop at the attempt budget.
    def transient(*_):
        raise intake.TransientExtractionError("Service unavailable")

    monkeypatch.setattr(intake, "extract", transient)
    client.post(SAMPLE)
    for _ in range(intake.MAX_ATTEMPTS):
        assert intake.process_one()
        assert not intake.process_one()
        expire_lease()
    assert not intake.process_one()
    assert client.get(REGISTER).json()[0]["status"] == "failed"


def test_ambiguous_supplier(client):
    # Matching must abstain if a name identifies multiple suppliers.
    with Session(engine()) as db, db.begin():
        db.add(Supplier(id="other", name="Demo Technik GmbH"))
        assert identify_supplier(db, extracted()) is None


def test_upload_session_limit(client):
    # Upload and sample routes must share the same per-session allowance.
    for _ in range(20):
        assert client.post(SAMPLE).status_code == 202
    response = client.post(REGISTER, files={"file": ("invoice.xml", b"<Invoice/>")})
    assert response.status_code == 429
    assert len(client.get(REGISTER).json()) == 20
    with TestClient(app) as visitor:
        assert visitor.post(SAMPLE).status_code == 202


def test_secure_cross_site_session_cookie(client, monkeypatch):
    # Production can use a secure cookie when the static site calls the API origin.
    monkeypatch.setenv("SECURE_COOKIES", "true")
    monkeypatch.setenv("SESSION_COOKIE_SAMESITE", "none")
    cookie = client.get(REGISTER).headers["set-cookie"].lower()
    assert "secure" in cookie
    assert "samesite=none" in cookie


def test_cross_site_upload_requires_configured_frontend_origin(client, monkeypatch):
    # A configured static-site origin may post while an unrelated site remains blocked.
    from invoice_investigator import main

    monkeypatch.setattr(main, "ALLOWED_ORIGINS", {"https://invoice.example"})
    headers = {"sec-fetch-site": "cross-site", "origin": "https://attacker.example"}
    assert client.post(SAMPLE, headers=headers).status_code == 403
    headers["origin"] = "https://invoice.example"
    assert client.post(SAMPLE, headers=headers).status_code == 202


def test_unknown_invoice_lookup(client):
    # A missing identifier returns the same error on read and locked investigation paths.
    path = REGISTER + "/00000000-0000-0000-0000-000000000001"
    read = client.get(path)
    write = client.post(path + "/investigate")
    assert read.status_code == write.status_code == 404
    assert read.json() == write.json()
