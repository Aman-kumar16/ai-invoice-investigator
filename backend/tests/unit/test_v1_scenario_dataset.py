"""Verify the V1 fixtures independently of the invoice runtime."""

import json
import re
from decimal import Decimal
from pathlib import Path

import pytest
from pypdf import PdfReader

EVALS = Path(__file__).parents[3] / "evals"
ROOT = EVALS / "datasets/development"
PDFS = ROOT / "inputs/pdf"
CATALOGUE = json.loads((ROOT / "sample_catalogue.json").read_bytes())
CASES = json.loads((ROOT / "expected/cases.json").read_bytes())
SEED = json.loads((ROOT / "seed/procurement.json").read_bytes())
SUPPLIERS = {row["id"]: row for row in SEED["suppliers"]}
ORDERS = {row["po_number"]: row for row in SEED["purchase_orders"]}
SAMPLES = {row["id"]: row for row in CATALOGUE}


def test_catalogue_and_scenario_inventory():
    # Each catalogue entry has one PDF and one expectation across the nine documented scenarios.
    assert len(SAMPLES) == len(CATALOGUE) == len(CASES) == 11
    assert SAMPLES.keys() == {case["sample_id"] for case in CASES}
    assert {row["file_name"] for row in CATALOGUE} == {path.name for path in PDFS.glob("*.pdf")}
    assert len({row["file_path"] for row in CATALOGUE}) == len(CATALOGUE)
    for row in CATALOGUE:
        assert set(row) == {"id", "name", "description", "file_name", "file_path"}
        assert row["file_path"] == f"samples/{row['file_name']}"
    prd = (EVALS.parent / "docs/PRD.md").read_text(encoding="utf-8")
    documented_samples = {
        (scenario, sample_id)
        for scenario, samples in re.findall(r"^\| (S\d{2}) · (.*?) \|", prd, re.MULTILINE)
        for sample_id in re.findall(r"`([^`]+)`", samples)
    }
    assert documented_samples == {(case["scenario"], case["sample_id"]) for case in CASES}


@pytest.mark.parametrize("case", CASES, ids=[case["sample_id"] for case in CASES])
def test_pdf_facts(case):
    # Read each supplied PDF and check its printed claims and totals without a provider call.
    sample = SAMPLES[case["sample_id"]]
    assert sample["file_name"] == f"{case['invoice_number']}.pdf"
    (page,) = PdfReader(PDFS / sample["file_name"]).pages
    text = page.extract_text()
    assert case["invoice_number"] in text
    assert f"VAT ID: {SUPPLIERS[case['supplier_id']]['vat_id']}" in text
    assert "Currency EUR" in text
    po_number = case["po_number"]
    if po_number is None:
        assert "Purchase Order Not provided" in text
        assert not re.search(r"\bPO-\d+\b", text)
    else:
        assert re.search(
            rf"^(?:Order Number|PO Reference|Purchase Order) {po_number}$", text, re.MULTILINE
        )
        if po_number in ORDERS:
            assert ORDERS[po_number]["supplier_id"] == case["supplier_id"]

    quantity = case["quantity"]
    price = Decimal(case["unit_price"])
    line_total = quantity * price
    assert re.search(
        rf"^\d+ .+ {quantity} \S+ {re.escape(f'{price:,.2f}')} "
        rf"{re.escape(f'{line_total:,.2f}')}$",
        text,
        re.MULTILINE,
    )
    freight = Decimal(case["freight"])
    if freight:
        assert f"Shipping / freight charge {freight:,.2f}" in text
    net, tax, gross = (
        Decimal(case[field]) for field in ("net_amount", "tax_amount", "gross_amount")
    )
    assert line_total + freight == net
    assert net + tax == gross
    assert f"Net total EUR {net:,.2f}" in text
    assert f"VAT (19%) EUR {tax:,.2f}" in text
    assert f"Total payable EUR {gross:,.2f}" in text
