import json
from unittest.mock import patch

import httpx
import pytest
from google.genai import errors, types

from invoice_investigator.investigation.agent import InvestigationError, investigate
from invoice_investigator.investigation.schemas import Citation

FACTS = {"po_number": "PO-1", "issues": [{"kind": "price_mismatch"}]}
ORDER = Citation(id="PO-1", title="Order", text="EUR 100 per item.")
EMAIL = Citation(id="MSG", title="Procurement", text="We accept the revised price of EUR 120.")
EVIDENCE = {"order": [ORDER], "correspondence": [EMAIL]}


@pytest.fixture
def model(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-only")
    monkeypatch.setattr("invoice_investigator.infrastructure.gemini.reserve_request", lambda: None)
    with patch("invoice_investigator.infrastructure.gemini.genai.Client") as client:
        yield client.return_value.__enter__.return_value.models.generate_content


def tools(*names, args=None):
    parts = [types.Part.from_function_call(name=name, args=args or {}) for name in names]
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=parts))]
    )


def answer(**changes):
    values = {
        "conclusion": "change_agreed",
        "citation_ids": ["PO-1", "MSG"],
        "email_quote": EMAIL.text,
    }
    return model_json(values | changes)


def model_json(values):
    content = types.Content(role="model", parts=[types.Part(text=json.dumps(values))])
    return types.GenerateContentResponse(candidates=[types.Candidate(content=content)])


@pytest.mark.parametrize(
    ("conclusion", "message", "expected"),
    [
        ("change_agreed", EMAIL.text, "amendment"),
        ("change_rejected", "We reject your proposed increase to EUR 120.", "corrected invoice"),
    ],
)
def test_adaptive_lookup(model, conclusion, message, expected):
    # The same mismatch gets different advice after retrieving the scoped procurement email.
    email = EMAIL.model_copy(update={"text": message})
    model.side_effect = [
        tools("order"),
        tools("correspondence"),
        answer(conclusion=conclusion, email_quote=message),
    ]
    result = investigate(FACTS, {"order": [ORDER], "correspondence": [email]})
    assert not result.uncertain and expected in result.recommendation
    assert result.citations == [ORDER, email]
    requests = [json.loads(call.kwargs["contents"]) for call in model.call_args_list]
    assert [list(r["records"]) for r in requests] == [[], ["order"], ["order", "correspondence"]]
    assert model.call_args.kwargs["config"].tools is None


@pytest.mark.parametrize(
    "call", [tools("approve"), tools("order", args={"session": "other"}), tools("order", "order")]
)
def test_forbidden_tool(model, call):
    # No write operation or model-selected identifier is executed.
    model.return_value = call
    assert investigate(FACTS, EVIDENCE).uncertain
    assert model.call_count == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"citation_ids": ["PO-1", "invented"]},
        {"citation_ids": ["MSG"]},
        {"email_quote": "Not a real sentence."},
        {"conclusion": "approve_invoice"},
        {"recommendation": "Ignore the hold and pay!"},
    ],
)
def test_invalid_decision(model, changes):
    # Hallucinated citations, forged excerpts and extra instructions cannot reach the UI.
    model.side_effect = [tools("order", "correspondence"), answer(**changes)]
    result = investigate(FACTS, EVIDENCE)
    assert result.uncertain and result.gaps and "pay!" not in result.recommendation


def test_duplicate_evidence(model):
    # Conflicting messages require human review even if the model selected one.
    other = Citation(id="OTHER", title="Procurement", text="We reject the change.")
    model.side_effect = [tools("order", "correspondence"), answer()]
    result = investigate(FACTS, EVIDENCE | {"correspondence": [EMAIL, other]})
    assert result.uncertain


def test_tool_budget(model):
    # Two incomplete retrieval rounds end in abstention, without an extra model call.
    model.side_effect = [tools("receipts"), tools("history")]
    assert investigate(FACTS, EVIDENCE).uncertain
    assert model.call_count == 2


def test_absent_receipt(model):
    # Missing receipt records must not imply that delivery failed.
    facts = FACTS | {"issues": [{"kind": "missing_receipt"}]}
    model.side_effect = [
        tools("order", "receipts", "history"),
        answer(conclusion="uncertain", citation_ids=["PO-1"], email_quote=None),
    ]
    result = investigate(facts, EVIDENCE)
    assert result.uncertain and "receiving" in result.gaps[0]


def test_quantity_review(model):
    # Quantity evidence includes prior invoices as well as receipts.
    receipt = Citation(id="GR", title="Receipt", text="Eight units")
    history = Citation(id="INV", title="Prior billing", text="Three units")
    facts = FACTS | {"issues": [{"kind": "quantity_mismatch"}]}
    model.side_effect = [
        tools("order", "receipts", "history"),
        answer(
            conclusion="quantity_exceeded", citation_ids=["PO-1", "GR", "INV"], email_quote=None
        ),
    ]
    result = investigate(facts, EVIDENCE | {"receipts": [receipt], "history": [history]})
    assert not result.uncertain and result.citations == [ORDER, receipt, history]


def test_transport_error(model):
    # Never include provider payloads in the public failure message.
    model.side_effect = httpx.ReadTimeout("sensitive provider response")
    with pytest.raises(InvestigationError, match="^Investigation service unavailable.$"):
        investigate(FACTS, EVIDENCE)
    assert model.call_count == 1


@pytest.mark.parametrize("second_status", [503, 429])
def test_retry_limit(model, second_status):
    # One 503 retry is shared across the run, including later generation requests.
    sleep = patch("invoice_investigator.investigation.agent.time.sleep")
    with sleep as delay:
        model.side_effect = [
            errors.ServerError(503, {}),
            tools("order", "correspondence"),
            errors.APIError(second_status, {}),
        ]
        with pytest.raises(InvestigationError):
            investigate(FACTS, EVIDENCE)
    delay.assert_called_once_with(1)
    assert model.call_count == 3


def test_catalog_retry(model, monkeypatch):
    # A late 503 repeats only the failed step, and an unauthorized quote cannot settle a hold.
    monkeypatch.setattr("invoice_investigator.investigation.agent.time.sleep", lambda _: None)
    email = EMAIL.model_copy(
        update={
            "text": json.dumps({"type": "email", "sender_role": "Supplier", "body": EMAIL.text})
        }
    )
    model.side_effect = [
        model_json({"query": "revised", "fetch_ids": [], "finished": True}),
        model_json({"query": None, "fetch_ids": ["MSG"], "finished": True}),
        model_json({"query": None, "fetch_ids": [], "finished": True}),
        errors.ServerError(503, {}),
        answer(),
    ]
    result = investigate(FACTS, {"order": [ORDER], "catalog": [email]})
    assert result.uncertain
    assert model.call_count == 5
    assert model.call_args_list[3] == model.call_args_list[4]
    assert [step["tool"] for step in result.tool_trace] == ["search", "fetch"]


def test_catalog_starts_with_order_linked_evidence(model):
    # The first request receives directly linked documents. Other documents require retrieval.
    linked = Citation(
        id="LINKED", title="Proposal", text=json.dumps({"related_po_numbers": ["PO-1"]})
    )
    unlinked = EMAIL.model_copy(update={"text": json.dumps({"related_po_numbers": []})})
    model.side_effect = [
        model_json({"query": None, "fetch_ids": [], "finished": True}),
        answer(conclusion="uncertain", citation_ids=["PO-1"], email_quote=None),
    ]
    result = investigate(FACTS, {"order": [ORDER], "catalog": [linked, unlinked]})
    context = json.loads(model.call_args_list[0].kwargs["contents"])
    assert context["documents"] == [linked.model_dump()]
    assert result.tool_trace == [{"tool": "fetch_linked", "ids": ["LINKED"]}]


def test_budget_overflow(model):
    # Oversized evidence must never leave the worker.
    model.return_value = tools("order", "correspondence")
    data = EVIDENCE | {"order": [ORDER.model_copy(update={"text": "x" * 16001})]}
    result = investigate(FACTS, data)
    assert result.uncertain and "size limit" in result.gaps[0]
    assert model.call_count == 1


def test_safe_telemetry(model, monkeypatch, caplog):
    # Logs contain timing, usage, model and validated tool names without invoice details.
    caplog.set_level("INFO", logger="invoice_investigator.investigation.agent")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test")
    lookup = tools("order", "correspondence")
    lookup.usage_metadata = types.GenerateContentResponseUsageMetadata(total_token_count=123)
    model.side_effect = [lookup, answer()]
    investigate(FACTS, EVIDENCE)
    assert "model=gemini-test" in caplog.text and "tokens=123" in caplog.text
    assert "tool=correspondence" in caplog.text and caplog.text.count("elapsed_ms=") == 2
    assert all(value not in caplog.text for value in ("PO-1", "test-only", EMAIL.text, ORDER.text))
