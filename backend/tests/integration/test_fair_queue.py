from datetime import timedelta
from unittest.mock import Mock

from fastapi.testclient import TestClient

from invoice_investigator.db.session import now
from invoice_investigator.extraction.errors import ExtractionDeferred
from invoice_investigator.jobs import intake
from invoice_investigator.main import app

from .helpers import SAMPLE, ordered


def test_ready_sessions_take_turns(client):
    # A visitor with an older batch yields a turn to another waiting session.
    first = client.post(SAMPLE).json()["id"]
    second = client.post(SAMPLE).json()["id"]
    with TestClient(app) as visitor:
        other = visitor.post(SAMPLE).json()["id"]
    expected = [first, other, second]
    for invoice in expected:
        work = intake.claim()
        assert work.invoice_id == invoice
        intake.finish(work, data=ordered())


def test_intake_waits_for_minute_capacity(client, monkeypatch):
    # A pre-call deferral spends no attempt and another ready job can run.
    later = now() + timedelta(seconds=30)
    delayed = client.post(SAMPLE).json()["id"]
    ready = client.post(SAMPLE).json()["id"]
    extract = Mock(side_effect=ExtractionDeferred(later))
    monkeypatch.setattr(intake, "extract", extract)
    assert intake.process_one()
    work = intake.claim()
    assert work.invoice_id == ready
    intake.finish(work, data=ordered())
    assert intake.claim() is None
    monkeypatch.setattr(intake, "now", lambda: later)
    resumed = intake.claim()
    assert resumed.invoice_id == delayed
    assert resumed.attempt == 1
