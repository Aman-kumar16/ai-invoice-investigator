"""V1 invoice HTTP and worker behavior against migrated PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import timedelta
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from invoice_investigator.db.session import engine, now
from invoice_investigator.extraction.errors import (
    ExtractionDeferred,
    ExtractionError,
    TransientExtractionError,
)
from invoice_investigator.invoices.schemas import V1InvoiceData
from invoice_investigator.v1_main import app, create_app

from .test_procurement import database, procurement_client, seeded

__all__ = ["database", "procurement_client", "seeded"]


def test_hosted_health_and_secure_session(procurement_client, monkeypatch):
    # The health probe is stateless and the register issues a host-only HTTPS cookie.
    monkeypatch.setenv("SECURE_COOKIES", "true")
    response = procurement_client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert "set-cookie" not in response.headers

    with TestClient(app, base_url="https://frontend.example") as browser:
        response = browser.get("/api/v1/invoices")
        assert response.status_code == 200
        cookie = response.headers["set-cookie"].lower()
        assert all(flag in cookie for flag in ("httponly", "secure", "samesite=lax"))
        assert "domain=" not in cookie
        assert "set-cookie" not in browser.get("/api/v1/invoices").headers


def test_submission_is_persisted_and_session_scoped(procurement_client, monkeypatch):
    # A catalogue selection queues a new invoice visible only to its submitting session.
    monkeypatch.setenv("INVOICE_CATALOGUE", "../evals/datasets/development/sample_catalogue.json")
    client = procurement_client
    response = client.post("/api/v1/invoices", json={"sample_id": "s01"})
    assert response.status_code == 202
    invoice_id = response.json()["invoice_id"]
    assert client.get("/api/v1/invoices").json()[0]["id"] == invoice_id
    detail = client.get(f"/api/v1/invoices/{invoice_id}").json()
    assert detail["validation_status"] == "pending"
    assert detail["job"]["status"] == "queued"
    assert detail["lines"] == []
    with TestClient(app) as visitor:
        assert visitor.get("/api/v1/invoices").json() == []
        assert visitor.get(f"/api/v1/invoices/{invoice_id}").status_code == 404


def test_preview_and_document_access(procurement_client, monkeypatch):
    # Preview leaves the register empty and document access is scoped to the submitter.
    monkeypatch.setenv("INVOICE_CATALOGUE", "../evals/datasets/development/sample_catalogue.json")
    client = procurement_client
    response = client.get("/api/v1/invoice-samples")
    assert response.status_code == 200
    assert len(response.json()) == 11
    assert set(response.json()[0]) == {"id", "name", "description", "file_name"}
    from invoice_investigator.infrastructure import storage

    monkeypatch.setattr(storage, "read_pdf", lambda key: b"%PDF-1.4 fixture")
    response = client.get("/api/v1/invoice-samples/s01")
    assert response.headers["content-type"] == "application/pdf"
    assert client.get("/api/v1/invoices").json() == []
    invoice_id = client.post("/api/v1/invoices", json={"sample_id": "s01"}).json()["invoice_id"]
    path = f"/api/v1/invoices/{invoice_id}/document"
    assert client.get(path).content == response.content
    with TestClient(app) as visitor:
        assert visitor.get(path).status_code == 404


def test_worker_persists_validation_and_reopening_does_not_repeat(procurement_client, monkeypatch):
    # Process a submitted sample through the worker and observe only persisted HTTP results.
    from invoice_investigator.invoices.schemas import InvoiceData
    from invoice_investigator.v1_worker import process_one

    monkeypatch.setenv("INVOICE_CATALOGUE", "../evals/datasets/development/sample_catalogue.json")
    client = procurement_client
    invoice_id = client.post("/api/v1/invoices", json={"sample_id": "s01"}).json()["invoice_id"]
    data = InvoiceData.model_validate(
        {
            "invoice_number": "DT-2026-101",
            "invoice_date": "2026-12-10",
            "supplier_name": "Demo Technik GmbH",
            "supplier_vat_id": "DE000000001",
            "buyer_name": None,
            "po_number": "PO-001",
            "currency": "EUR",
            "payment_due_date": None,
            "net_total": "1000",
            "vat_total": "190",
            "gross_total": "1190",
            "lines": [
                {
                    "description": "USB-C docking station",
                    "po_line_number": "1",
                    "unit": "C62",
                    "quantity": "10",
                    "unit_price": "100",
                    "net_amount": "1000",
                    "vat_rate": "19",
                }
            ],
        }
    )
    assert process_one(read_pdf=lambda key: key.encode(), extract=lambda pdf: data)
    path = f"/api/v1/invoices/{invoice_id}"
    detail = client.get(path).json()
    assert detail["validation_status"] == "matched", detail["validation_results"]
    assert detail["job"]["status"] == "completed"
    assert detail["lines"][0]["purchase_order_line_id"] == "pol-001"
    assert client.get(path).json() == detail


ROOT = Path(__file__).parents[3] / "evals/datasets/development"

# Transcribed independently from the supplied PDFs. S08 is submitted again below.
SCENARIOS = [
    ("s01", "DT-2026-101", 1, "PO-001", "USB-C docking station", 10, 100, 1000, 190, 1190, None),
    ("s02", "DI-2026-102", 2, "PO-002", "Industrial bearing 6205", 60, 20, 1200, 228, 1428, None),
    ("s03-a", "DI-2026-103", 2, "PO-003", "Industrial bearing 6305", 60, 20, 1200, 228, 1428, None),
    ("s03-b", "DI-2026-104", 2, "PO-003", "Industrial bearing 6305", 40, 20, 800, 152, 952, None),
    (
        "s04",
        "DT-2026-105",
        1,
        "PO-004",
        "Business laptop 14-inch",
        20,
        850,
        17000,
        3230,
        20230,
        "unit_price",
    ),
    (
        "s05",
        "DI-2026-106",
        2,
        "PO-005",
        "Steel mounting bracket",
        120,
        20,
        2400,
        456,
        2856,
        "ordered_quantity",
    ),
    (
        "s06",
        "DI-2026-107",
        2,
        "PO-006",
        "Hydraulic filter HF-20",
        50,
        40,
        2000,
        380,
        2380,
        "received_quantity",
    ),
    (
        "s07",
        "DB-2026-108",
        3,
        "PO-999",
        "Ergonomic office chair",
        30,
        50,
        1500,
        285,
        1785,
        "purchase_order",
    ),
    (
        "s07-missing",
        "DB-2026-109",
        3,
        None,
        "Ergonomic office chair",
        30,
        50,
        1500,
        285,
        1785,
        "purchase_order",
    ),
    ("s08", "DB-2026-110", 3, "PO-008", "A4 paper carton", 20, 25, 500, 95, 595, None),
    (
        "s09",
        "DT-2026-111",
        1,
        "PO-009",
        "USB-C docking station",
        10,
        100,
        1075,
        "204.25",
        "1279.25",
        "unexpected_charges",
    ),
]


def claims(case):
    sample, number, supplier, po, item, qty, price, net, tax, gross, _ = case
    names = {1: "Demo Technik GmbH", 2: "Demo Industriebedarf GmbH", 3: "Demo Bürobedarf GmbH"}
    return V1InvoiceData.model_validate(
        {
            "invoice_number": number,
            "invoice_date": "2026-12-10" if sample != "s03-b" else "2026-12-11",
            "supplier_name": names[supplier],
            "supplier_vat_id": f"DE{supplier:09d}",
            "buyer_name": "Example Manufacturing GmbH",
            "po_number": po,
            "currency": "EUR",
            "payment_due_date": "2027-01-09" if sample != "s03-b" else "2027-01-10",
            "net_total": str(net),
            "vat_total": str(tax),
            "gross_total": str(gross),
            "lines": [
                {
                    "description": item,
                    "po_line_number": "1",
                    "unit": "C62",
                    "quantity": str(qty),
                    "unit_price": str(price),
                    "net_amount": str(qty * price),
                    "vat_rate": "19",
                }
            ],
            "charges": [
                {"reason": "Shipping / freight charge", "amount": "75", "line_number": None}
            ]
            if sample == "s09"
            else [],
            "charge_vat_rates": ["19"] if sample == "s09" else [],
        }
    )


@pytest.fixture
def invoice_client(procurement_client, monkeypatch):
    monkeypatch.setenv("INVOICE_CATALOGUE", str(ROOT / "sample_catalogue.json"))
    return procurement_client


def submit(client, sample_id):
    response = client.post("/api/v1/invoices", json={"sample_id": sample_id})
    assert response.status_code == 202
    return f"/api/v1/invoices/{response.json()['invoice_id']}"


@pytest.mark.parametrize(("quantity", "unit"), [("-2", "C62"), ("5", "KGM")])
def test_invalid_sibling_quantity_cannot_change_cumulative_billing(invoice_client, quantity, unit):
    # A bad line sharing a PO line reference cannot hide or inflate valid billed quantity.
    from invoice_investigator.v1_worker import process_one

    path = submit(invoice_client, "s01")
    data = claims(SCENARIOS[0])
    line = data.lines[0]
    data.lines = [
        line.model_copy(update={"quantity": "11", "net_amount": "1100"}),
        line.model_copy(update={"quantity": quantity, "unit": unit}),
    ]
    assert process_one(read_pdf=lambda key: b"pdf", extract=lambda pdf: data)
    findings = invoice_client.get(path).json()["validation_results"]
    for code in ("ordered_quantity", "received_quantity"):
        checks = [check for check in findings if check["check"] == code]
        assert [(check["status"], check.get("actual")) for check in checks] == [
            ("failed", "11"),
            ("skipped", None),
        ]


def test_ownership_mismatch_reports_both_supplier_ids(invoice_client):
    # The detail response identifies which verified and order suppliers differ.
    from invoice_investigator.v1_worker import process_one

    path = submit(invoice_client, "s01")
    data = claims(SCENARIOS[0]).model_copy(update={"po_number": "PO-002"})
    assert process_one(read_pdf=lambda key: b"pdf", extract=lambda pdf: data)
    findings = invoice_client.get(path).json()["validation_results"]
    check = next(check for check in findings if check["check"] == "purchase_order_ownership")
    assert (check["status"], check["expected"], check["actual"]) == ("failed", "SUP-001", "SUP-002")


def test_all_eleven_pdfs_and_session_billing(invoice_client, seeded):
    # Exercise all sample submissions with controlled model claims and actual PDF bytes.
    from invoice_investigator.v1_worker import process_one

    client = invoice_client
    prior_id = None
    for case in SCENARIOS:
        sample_id, number, *_, failure = case
        path = submit(client, sample_id)

        def read_pdf(key, number=number):
            assert key == f"samples/{number}.pdf"
            return (ROOT / "inputs/pdf" / f"{number}.pdf").read_bytes()

        def extract(pdf, case=case):
            assert pdf.startswith(b"%PDF")
            data = claims(case)
            if case[0] == "s01":
                # The provider can return the PDF's plain-language unit.
                data.lines = [data.lines[0].model_copy(update={"unit": "pcs"})]
            return data

        assert process_one(read_pdf=read_pdf, extract=extract)
        detail = client.get(path).json()
        assert detail["validation_status"] == ("exception" if failure else "matched")
        failed = {
            check["check"] for check in detail["validation_results"] if check["status"] == "failed"
        }
        assert failure in failed if failure else not failed
        if sample_id == "s03-a":
            prior_id = detail["id"]
            # Set up the precondition of S03. Approval itself is outside this increment.
            with seeded[0].begin() as connection:
                connection.execute(
                    text("UPDATE invoices SET approval_status='approved' WHERE id=:id"),
                    {"id": prior_id},
                )
                # A historical piece alias still counts toward cumulative billing.
                connection.execute(
                    text("UPDATE invoice_lines SET unit_of_measure='pcs' WHERE invoice_id=:id"),
                    {"id": prior_id},
                )
        if sample_id == "s03-b":
            check = next(
                check
                for check in detail["validation_results"]
                if check["check"] == "received_quantity"
            )
            assert check["prior_invoices"][0]["invoice_id"] == prior_id
            assert check["prior_invoices"][0]["approval_status"] == "approved"
        if sample_id == "s09":
            assert detail["additional_charges"] == [
                {"description": "Shipping / freight charge", "amount": "75"}
            ]
            assert (
                next(
                    check
                    for check in detail["validation_results"]
                    if check["check"] == "invoice_net"
                )["status"]
                == "passed"
            )
            assert (
                next(
                    check
                    for check in detail["validation_results"]
                    if check["check"] == "invoice_tax"
                )["status"]
                == "passed"
            )
        if sample_id.startswith("s07"):
            assert detail["purchase_order_id"] is None
            assert detail["lines"][0]["purchase_order_line_id"] is None
        if sample_id == "s08":
            duplicate = submit(client, sample_id)
            assert process_one(read_pdf=read_pdf, extract=extract)
            checks = client.get(duplicate).json()["validation_results"]
            assert [check["check"] for check in checks if check["status"] == "failed"] == [
                "duplicate_invoice"
            ]
            assert (
                next(check for check in checks if check["check"] == "duplicate_invoice")[
                    "original_invoice_id"
                ]
                == detail["id"]
            )


def test_concurrent_billing_reserves_available_quantity(invoice_client):
    # Two distinct invoices processed concurrently must not reserve the same receipts.
    from invoice_investigator.v1_worker import process_one

    first = submit(invoice_client, "s03-a")
    second = submit(invoice_client, "s03-b")
    together = Barrier(2, timeout=10)

    def process(number):
        def extract(_pdf):
            together.wait()
            return claims(SCENARIOS[2]).model_copy(update={"invoice_number": number})

        return process_one(read_pdf=lambda key: b"controlled PDF", extract=extract)

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert all(pool.map(process, ("one", "two")))
    details = [invoice_client.get(path).json() for path in (first, second)]
    assert sorted(row["validation_status"] for row in details) == ["exception", "matched"]


def test_quota_deferral_retry_exhaustion_and_manual_retry(invoice_client, seeded):
    # Deferred work spends no attempt; four transient failures require manual retry.
    from invoice_investigator.v1_worker import process_one

    path = submit(invoice_client, "s01")
    assert invoice_client.post(f"{path}/retry").status_code == 409
    read_pdf = lambda key: b"controlled PDF"
    retry_at = now() + timedelta(minutes=5)

    def defer(_pdf):
        raise ExtractionDeferred(retry_at)

    assert process_one(read_pdf=read_pdf, extract=defer)
    detail = invoice_client.get(path).json()
    assert detail["job"]["attempts"] == 0
    assert detail["job"]["status"] == "queued"
    assert not process_one(read_pdf=read_pdf, extract=defer)

    def transient(_pdf):
        raise TransientExtractionError("Temporary provider failure.", retry_at=retry_at)

    for attempt in range(1, 5):
        with seeded[0].begin() as connection:
            connection.execute(text("UPDATE processing_jobs SET available_at=now()"))
        assert process_one(read_pdf=read_pdf, extract=transient)
        detail = invoice_client.get(path).json()
        assert detail["job"]["attempts"] == attempt
        assert detail["validation_status"] == ("failed" if attempt == 4 else "pending")
    assert detail["job"]["error"] == "Temporary provider failure."
    assert detail["validation_results"] is None
    assert invoice_client.post(f"{path}/retry").status_code == 202
    detail = invoice_client.get(path).json()
    assert detail["validation_status"] == "pending"
    assert detail["job"]["attempts"] == 0
    assert detail["job"]["error"] is None

    def permanent(_pdf):
        raise ExtractionError("Unreadable PDF.")

    assert process_one(read_pdf=read_pdf, extract=permanent)
    detail = invoice_client.get(path).json()
    assert detail["job"]["attempts"] == 1
    assert detail["validation_status"] == "failed"


def test_stale_worker_cannot_finish_after_manual_retry(invoice_client, seeded):
    # Expire the original claim, recover the invoice, then deliver its old response late.
    from invoice_investigator.v1_worker import process_one

    path = submit(invoice_client, "s01")

    def permanent(_pdf):
        raise ExtractionError("Unreadable PDF.")

    def old_response(_pdf):
        with seeded[0].begin() as connection:
            connection.execute(text("UPDATE processing_jobs SET available_at=now()"))
        assert process_one(read_pdf=lambda key: b"new", extract=permanent)
        assert invoice_client.post(f"{path}/retry").status_code == 202
        assert process_one(read_pdf=lambda key: b"new", extract=lambda pdf: claims(SCENARIOS[0]))
        return claims(SCENARIOS[0]).model_copy(update={"invoice_number": "stale"})

    assert process_one(read_pdf=lambda key: b"old", extract=old_response)
    detail = invoice_client.get(path).json()
    assert detail["invoice_number"] == "DT-2026-101"
    assert detail["job"]["attempts"] == 1
    assert len(detail["lines"]) == 1


def test_new_app_and_connection_reopen_persisted_invoice(invoice_client):
    # Recreate the application and engine with the same cookie and no seed operation.
    from invoice_investigator.v1_worker import process_one

    path = submit(invoice_client, "s01")
    assert process_one(read_pdf=lambda key: b"sample", extract=lambda pdf: claims(SCENARIOS[0]))
    before = invoice_client.get(path).json()
    engine().dispose()
    engine.cache_clear()
    with TestClient(create_app(), cookies=dict(invoice_client.cookies)) as restarted:
        assert restarted.get(path).json() == before
        assert len(restarted.get("/api/v1/purchase-orders").json()) == 10


def test_gemini_budget_counts_actual_requests_and_defers(invoice_client, monkeypatch):
    # Keep PDF parsing, the real PostgreSQL quota transaction, and job dispatch in the test.
    from invoice_investigator.infrastructure import gemini
    from invoice_investigator.v1_worker import process_one

    calls = []

    def generate_content(**request):
        calls.append(request["contents"])
        return SimpleNamespace(text=claims(SCENARIOS[0]).model_dump_json())

    @contextmanager
    def provider(*args):
        yield SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))

    monkeypatch.setattr(gemini, "client", provider)
    monkeypatch.setenv("GEMINI_API_KEY", "fixture")
    monkeypatch.setenv("GEMINI_DAILY_REQUEST_LIMIT", "1")
    monkeypatch.setenv("GEMINI_MINUTE_REQUEST_LIMIT", "5")
    first = submit(invoice_client, "s01")
    second = submit(invoice_client, "s01")

    def read_pdf(key):
        return (ROOT / "inputs/pdf" / Path(key).name).read_bytes()

    assert process_one(read_pdf=read_pdf)
    assert process_one(read_pdf=read_pdf)
    assert len(calls) == 1
    assert "DT-2026-101" in calls[0]
    assert invoice_client.get(first).json()["job"]["status"] == "completed"
    job = invoice_client.get(second).json()["job"]
    assert (job["status"], job["attempts"], job["error"]) == ("queued", 0, None)


def test_submission_rolls_back_if_job_insert_fails(invoice_client, seeded):
    # Force PostgreSQL to reject job creation and verify no orphan invoice is committed.
    with seeded[0].begin() as connection:
        connection.execute(text("ALTER TABLE processing_jobs ADD CHECK (false)"))
    with TestClient(app, raise_server_exceptions=False) as failing:
        assert failing.post("/api/v1/invoices", json={"sample_id": "s01"}).status_code == 500
    with seeded[0].connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM invoices")) == 0


def test_invalid_vat_and_exceptional_invoice_do_not_reserve_quantity(invoice_client):
    # A name alone cannot identify the supplier, and an exceptional invoice cannot reserve stock.
    from invoice_investigator.v1_worker import process_one

    def process(data):
        assert process_one(read_pdf=lambda key: b"controlled PDF", extract=lambda pdf: data)

    invalid_vat = submit(invoice_client, "s01")
    normal = claims(SCENARIOS[0])
    process(normal.model_copy(update={"supplier_vat_id": None}))
    detail = invoice_client.get(invalid_vat).json()
    assert detail["supplier_id"] is None
    assert detail["purchase_order_id"] is None
    assert detail["validation_status"] == "exception"

    exceptional = submit(invoice_client, "s01")
    process(normal.model_copy(update={"invoice_number": "mismatch", "gross_total": "1189"}))
    assert invoice_client.get(exceptional).json()["validation_status"] == "exception"
    eligible = submit(invoice_client, "s01")
    process(normal.model_copy(update={"invoice_number": "valid"}))
    assert invoice_client.get(eligible).json()["validation_status"] == "matched"
