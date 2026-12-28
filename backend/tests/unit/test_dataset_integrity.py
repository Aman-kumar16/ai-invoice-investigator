"""Check the supplied development documents against their separate answer keys."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from pypdf import PdfReader

from invoice_investigator.samples import SAMPLES

ROOT = Path(__file__).parents[3] / "evals/datasets/development"


def read_json(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


TARGETS = read_json("expected/normalized.json")
CASES = read_json("expected/cases.json")


def test_case_documents():
    # Each filename must identify one document, even across different input folders.
    assert len({case["id"] for case in CASES}) == len(CASES)
    paths = {step.get("upload", "inputs/invoice.pdf") for case in CASES for step in case["steps"]}
    assert len(paths) == len(TARGETS)
    assert {Path(path).name for path in paths} == TARGETS.keys()
    for path in paths:
        document = (ROOT / path).resolve()
        assert document.is_relative_to((ROOT / "inputs").resolve())
        assert document.is_file()


@pytest.mark.parametrize("filename", [name for name in TARGETS if name.endswith(".pdf")])
def test_pdf_facts(filename):
    # Check the printed values independently of mocked model transcription.
    (path,) = (ROOT / "inputs").rglob(filename)
    invoice = TARGETS[filename]
    text = " ".join(" ".join(page.extract_text() for page in PdfReader(path).pages).split())
    for key in ("invoice_number", "buyer_name", "supplier_name"):
        assert invoice[key] in text
    for key in ("invoice_date", "payment_due_date"):
        assert date.fromisoformat(invoice[key]).strftime("%d.%m.%Y") in text
    if invoice["po_number"]:
        assert f"Bestellnummer {invoice['po_number']}" in text
    else:
        assert "Bestellnummer" not in text

    net = Decimal(0)
    for line in invoice["lines"]:
        fields = ("po_line_number", "description", "quantity", "unit", "unit_price", "net_amount")
        assert " ".join(line[field] for field in fields) in text
        assert Decimal(line["quantity"]) * Decimal(line["unit_price"]) == Decimal(
            line["net_amount"]
        )
        net += Decimal(line["net_amount"])
    for charge in invoice["charges"]:
        assert charge["reason"] in text and charge["amount"] in text
        net += Decimal(charge["amount"])
    assert net == Decimal(invoice["net_total"])
    assert net + Decimal(invoice["vat_total"]) == Decimal(invoice["gross_total"])
    for field in ("net_total", "vat_total", "gross_total"):
        assert f"{invoice[field]} {invoice['currency']}" in text


def test_price_evidence():
    # The same PDF has different allowed evidence depending on how it was submitted.
    seed = read_json("seed/procurement-v0.6.json")
    suppliers = {order["number"]: order["supplier_id"] for order in seed["purchase_orders"]}
    for case in CASES:
        for step in case["steps"]:
            if "expected_investigation" not in step:
                continue
            order = step["expected_po_number"]
            assert suppliers[order] == step["expected_supplier_id"]
            available = {order}
            if sample := step.get("sample_case_id"):
                assert sample in SAMPLES
                evidence = read_json(f"inputs/{sample}.json")
                assert evidence["case_id"] == sample
                assert any(
                    po["po_number"] == order and po["supplier_id"] == suppliers[order]
                    for po in evidence["purchase_orders"]
                )
                available.update(
                    doc["document_id"]
                    for doc in evidence["supporting_documents"]
                    if order in doc["related_po_numbers"]
                    or (
                        not doc["related_po_numbers"] and doc.get("supplier_id") == suppliers[order]
                    )
                )
            expected = step["expected_investigation"]
            assert set(expected["evidence_ids"]) <= available
            assert available.isdisjoint(expected.get("must_not_cite", []))
