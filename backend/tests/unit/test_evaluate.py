"""Exercise the development scorer without spending model quota."""

import json
import runpy
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
from google.genai import models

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
