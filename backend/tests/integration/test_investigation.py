from datetime import timedelta
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from google.genai import errors, types
from sqlalchemy import select
from sqlalchemy.orm import Session

from invoice_investigator import worker
from invoice_investigator.db.models import (
    DemoSession,
    InvestigationRecord,
)
from invoice_investigator.db.session import engine, now
from invoice_investigator.infrastructure.gemini_budget import GeminiMinuteLimit
from invoice_investigator.investigation.schemas import Findings
from invoice_investigator.jobs import intake
from invoice_investigator.jobs import investigation as investigation_jobs
from invoice_investigator.main import app

from .helpers import BASE, REGISTER, SAMPLE, ordered, submit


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
    intake.finish(intake.claim(), data=invoice)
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
    intake.finish(intake.claim(), data=ordered())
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


@pytest.mark.parametrize(
    ("limit_setting", "limit", "message"),
    [
        ("GEMINI_DAILY_REQUEST_LIMIT", 3, None),
        ("GEMINI_DAILY_REQUEST_LIMIT", 2, "daily Gemini limit"),
        ("GEMINI_MINUTE_REQUEST_LIMIT", 2, "Review the evidence manually"),
    ],
)
def test_provider_503_recovery(client, monkeypatch, limit_setting, limit, message):
    # Each provider attempt consumes budget, including a failed call and its retry.
    path = held_invoice(client, case=None)
    endpoint = path + "/investigate"
    assert client.post(endpoint).status_code == 202
    monkeypatch.setenv("GEMINI_API_KEY", "test-only")
    monkeypatch.setenv(limit_setting, str(limit))
    monkeypatch.setattr("invoice_investigator.investigation.agent.time.sleep", lambda _: None)
    lookup = types.GenerateContentResponse(
        candidates=[
            types.Candidate(
                content=types.Content(
                    parts=[
                        types.Part.from_function_call(name=name, args={})
                        for name in ("order", "correspondence")
                    ]
                )
            )
        ]
    )
    final = types.GenerateContentResponse(
        candidates=[
            types.Candidate(
                content=types.Content(
                    parts=[
                        types.Part(
                            text='{"conclusion":"uncertain","citation_ids":["PO-001"],"email_quote":null}'
                        )
                    ]
                )
            )
        ]
    )
    with patch("invoice_investigator.infrastructure.gemini.genai.Client") as provider:
        generate = provider.return_value.__enter__.return_value.models.generate_content
        generate.side_effect = [lookup, errors.ServerError(503, {}), final]
        assert investigation_jobs.process_one()
        assert not investigation_jobs.process_one()
    row = client.get(path).json()
    if message:
        assert row["investigation"]["status"] == "failed"
        assert message in row["investigation"]["error"]
    else:
        assert row["investigation"]["status"] == "completed"
        assert row["investigation"]["result"]["uncertain"]
    assert row["matching"]["status"] == "hold"
    assert generate.call_count == limit


def test_investigation_waits_before_first_request(client, monkeypatch):
    # A minute denial before the first provider call returns the same investigation to the queue.
    path = held_invoice(client, case=None)
    assert client.post(path + "/investigate").status_code == 202
    later = now() + timedelta(seconds=30)

    def wait_for_capacity(*_):
        raise GeminiMinuteLimit(later)

    monkeypatch.setattr(investigation_jobs, "investigate", wait_for_capacity)
    assert investigation_jobs.process_one()
    assert client.get(path).json()["investigation"]["status"] == "queued"
    assert not investigation_jobs.process_one()
    monkeypatch.setattr(investigation_jobs, "now", lambda: later)
    assert investigation_jobs.claim()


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
    second = ordered(5)
    second.invoice_number = "INV-B"
    submit(client, second)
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
