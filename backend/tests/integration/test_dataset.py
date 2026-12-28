"""Run each development scenario in its own session with offline PDF transcription."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from invoice_investigator.db.demo_seed import seed
from invoice_investigator.db.models import InvoiceRecord
from invoice_investigator.db.session import engine
from invoice_investigator.extraction import pdf
from invoice_investigator.investigation.evidence import snapshot
from invoice_investigator.invoices.schemas import InvoiceData
from invoice_investigator.jobs import intake

from .helpers import BASE, REGISTER

DATASET = Path(__file__).parents[3] / "evals/datasets/development"
EXPECTED = DATASET / "expected"
CASES = json.loads((EXPECTED / "cases.json").read_text(encoding="utf-8"))
FIELDS = json.loads((EXPECTED / "normalized.json").read_text(encoding="utf-8"))


def submit_step(client, step, monkeypatch):
    sample = step.get("sample_case_id")
    path = DATASET / step.get("upload", "inputs/invoice.pdf")
    fields = FIELDS[path.name]

    def transcribe(text):
        # Check that the real PDF was read before substituting the model response.
        assert path.parent.name != "format-smoke"
        assert fields["invoice_number"] in text.split()
        return InvoiceData.model_validate(fields)

    monkeypatch.setattr(pdf, "_model_invoice", transcribe)
    if sample:
        response = client.post(f"{BASE}/samples/{sample}")
    else:
        response = client.post(REGISTER, files={"file": (path.name, path.read_bytes())})
    assert response.status_code == 202
    assert intake.process_one()
    invoice = client.get(f"{REGISTER}/{response.json()['id']}").json()
    assert invoice["status"] == "completed"
    if path.parent.name == "format-smoke":
        # XML can spell the same rate as 19 or 19.00.
        data = invoice["data"]
        for actual, expected in zip(data["lines"], fields["lines"], strict=True):
            assert Decimal(actual["vat_rate"]) == Decimal(expected["vat_rate"])
            actual["vat_rate"] = expected["vat_rate"]
        assert data == fields
    return invoice


def check_evidence(invoice_id, expected):
    # Check which evidence is available without asking the model for a recommendation.
    with Session(engine()) as db:
        _, records = snapshot(db, db.get(InvoiceRecord, invoice_id))
    available = {record.id for group in records.values() for record in group}
    assert set(expected["evidence_ids"]) <= available
    assert available.isdisjoint(expected.get("must_not_cite", []))


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_development_case(client, monkeypatch, case):
    # Keep every step in the same session so prior bills and duplicate checks apply.
    monkeypatch.setenv("SAMPLE_DIR", str(DATASET / "inputs"))
    with Session(engine()) as db, db.begin():
        seed(db, DATASET / "seed/procurement-v0.6.json")
    for step in case["steps"]:
        invoice = submit_step(client, step, monkeypatch)
        match = invoice["matching"]
        assert invoice["supplier_id"] == step["expected_supplier_id"]
        assert match["po_number"] == step["expected_po_number"]
        assert invoice["review"]["decision"] == step.get("expected_decision", "pending")
        if step.get("expected_not_matched"):
            assert match["status"] in {"hold", "review"}
        else:
            assert match["status"] == step["expected_validation_status"]
            assert sorted(i["kind"] for i in match["issues"]) == sorted(step["expected_issues"])
        if "expected_receipt_ids" in step:
            assert sorted(match["receipt_ids"]) == sorted(step["expected_receipt_ids"])
        if "expected_available_quantity" in step:
            # At the boundary, a successful match bills the entire available quantity.
            quantity = next(
                (i["expected"] for i in match["issues"] if i["kind"] == "quantity_mismatch"),
                invoice["data"]["lines"][0]["quantity"],
            )
            assert Decimal(quantity) == Decimal(step["expected_available_quantity"])
        if "expected_net_difference" in step:
            assert match["issues"][0]["net_delta"] == step["expected_net_difference"]
        if "expected_investigation" in step:
            check_evidence(invoice["id"], step["expected_investigation"])
