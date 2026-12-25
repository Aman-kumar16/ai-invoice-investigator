"""Exercise the development scorer without spending model quota."""

import json
import runpy
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
from google.genai import models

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

    def attempt(_):
        with pytest.raises(TimeoutError):
            models.Models.generate_content(None)
        with pytest.raises(RuntimeError, match="budget"):
            models.Models.generate_content(None)

    monkeypatch.setitem(runner["main"].__globals__, "evaluate", attempt)
    runner["main"]()
    assert provider.call_count == 1
    assert json.loads(capsys.readouterr().out.splitlines()[-1])["request"] == 1
