from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest

from invoice_investigator.extraction.errors import ExtractionError
from invoice_investigator.extraction.pdf import _model_invoice
from invoice_investigator.infrastructure import gemini_budget


def test_shared_minute_budget(client, monkeypatch):
    # Parallel workers share one rolling-minute limit, even across a clock-minute boundary.
    instant = datetime(2026, 12, 25, 16, 0, 59, tzinfo=UTC)
    monkeypatch.setattr(gemini_budget, "now", lambda: instant)
    monkeypatch.setenv("GEMINI_MINUTE_REQUEST_LIMIT", "2")

    def try_reserving(_):
        try:
            gemini_budget.reserve_request()
        except gemini_budget.GeminiLimitReached:
            return False
        return True

    with ThreadPoolExecutor(max_workers=4) as workers:
        assert sum(workers.map(try_reserving, range(4))) == 2
    instant += timedelta(seconds=1)
    with pytest.raises(gemini_budget.GeminiLimitReached, match="in a minute"):
        gemini_budget.reserve_request()
    instant += timedelta(seconds=59)
    gemini_budget.reserve_request()


def test_daily_budget_blocks_pdf_until_utc_rollover(client, monkeypatch):
    # A denied extraction never reaches Gemini, and the next UTC day restores the daily budget.
    instant = datetime(2026, 12, 25, 23, 59, 59, tzinfo=UTC)
    monkeypatch.setattr(gemini_budget, "now", lambda: instant)
    monkeypatch.setenv("GEMINI_DAILY_REQUEST_LIMIT", "1")
    monkeypatch.setenv("GEMINI_API_KEY", "test-only")
    gemini_budget.reserve_request()
    with patch("invoice_investigator.infrastructure.gemini.genai.Client") as provider:
        with pytest.raises(ExtractionError, match="midnight UTC"):
            _model_invoice("Synthetic invoice")
        generate = provider.return_value.__enter__.return_value.models.generate_content
        generate.assert_not_called()
    instant += timedelta(seconds=1)
    gemini_budget.reserve_request()
