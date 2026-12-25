"""Exercise the development scorer without spending model quota."""

import json
import runpy
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
from google.genai import models

from invoice_investigator.extraction import TransientExtractionError
from invoice_investigator.investigation import agent
from invoice_investigator.investigation.schemas import Citation, Findings

RUNNER = Path(__file__).parents[2] / "evaluate.py"


def test_field_scoring():
    # Keep identifiers exact even when the numeric fields have different scales.
    compare = runpy.run_path(str(RUNNER))["differences"]
    expected = {"invoice_number": "001", "lines": [{"quantity": "2.00", "unit_price": "100"}]}
    actual = {"invoice_number": "1", "lines": [{"quantity": "2", "unit_price": "101"}]}
    assert compare(expected, actual) == ["invoice_number", "lines.0.unit_price"]


def test_request_limit(monkeypatch, capsys):
    # A provider failure still spends one request from the local budget.
    runner = runpy.run_path(str(RUNNER))
    monkeypatch.setattr(sys, "argv", ["evaluate.py", ".", "--max-requests", "1"])
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    provider = Mock(side_effect=TimeoutError)
    monkeypatch.setattr(models.Models, "generate_content", provider)

    def attempt(_, **kwargs):
        with pytest.raises(TimeoutError):
            models.Models.generate_content(None)
        with pytest.raises(RuntimeError, match="budget"):
            models.Models.generate_content(None)

    monkeypatch.setitem(runner["main"].__globals__, "evaluate", attempt)
    runner["main"]()
    assert provider.call_count == 1
    assert json.loads(capsys.readouterr().out.splitlines()[-1])["request"] == 1


def test_chain_case_scores_each_approach_once(monkeypatch, capsys):
    # Case 21 must score the first result and avoid spending requests on a second run.
    runner = runpy.run_path(str(RUNNER))
    sources = [Citation(id=key, title=key, text=key) for key in ("PO-001", "AM-047", "MSG-104")]
    investigate = Mock(
        return_value=Findings(
            cause="Procurement rejected the increase.",
            recommendation="Keep the hold and ask the supplier for a corrected invoice.",
            uncertain=False,
            gaps=[],
            citations=sources,
        )
    )
    monkeypatch.setattr(agent, "investigate", investigate)
    runner["compare_advice"](
        "21",
        {
            "recommendation": "request supplier correction to EUR 100 per unit; retain hold until corrected invoice is received and revalidated",
            "evidence_ids": [source.id for source in sources],
        },
        {"po_number": "PO-001"},
        {},
    )
    investigate.assert_called_once()
    rules, agent_result = map(json.loads, capsys.readouterr().out.splitlines())
    assert not rules["correct"] and not rules["supported"]
    assert agent_result["correct"] and agent_result["supported"]
    assert agent_result["citation_ids"] == ["AM-047", "MSG-104", "PO-001"]


@pytest.mark.parametrize("retry_succeeds", [True, False])
def test_extraction_retries_once(monkeypatch, capsys, retry_succeeds):
    # A transient PDF error gets one more attempt, then passes control back to the scorer.
    runner = runpy.run_path(str(RUNNER))
    retry = runner["extract_for_evaluation"]
    result = object()
    unavailable = TransientExtractionError("temporarily unavailable")
    extract = Mock(side_effect=[unavailable, result if retry_succeeds else unavailable])
    monkeypatch.setitem(retry.__globals__, "extract", extract)
    if retry_succeeds:
        assert retry(b"invoice", "sample.pdf") is result
    else:
        with pytest.raises(TransientExtractionError):
            retry(b"invoice", "sample.pdf")
    assert extract.call_count == 2
    assert json.loads(capsys.readouterr().out)["retry"] is True


def test_unknown_case_cannot_be_silently_skipped(tmp_path):
    # Validate selected IDs before touching the provider, including identifiers with leading zeros.
    runner = runpy.run_path(str(RUNNER))
    expected = tmp_path / "expected"
    expected.mkdir()
    (expected / "cases.json").write_text('[{"id": "06"}]', encoding="utf-8")
    with pytest.raises(SystemExit, match="Unknown case IDs: 6"):
        runner["evaluate"](tmp_path, selected_cases={"6"})
