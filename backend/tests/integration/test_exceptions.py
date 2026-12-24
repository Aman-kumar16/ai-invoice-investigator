"""Exercise the holds that can be investigated from local records."""

import os
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from invoice_investigator.invoices.schemas import Charge
from invoice_investigator.jobs import intake, investigation
from invoice_investigator.main import app

from .helpers import REGISTER, SAMPLE, ordered, submit

INPUTS = Path(__file__).parents[3] / "evals/datasets/development/inputs"


def upload(client, name, replaces=None):
    source = INPUTS / f"{name}.xml"
    response = client.post(
        REGISTER,
        params={"replaces": replaces} if replaces else {},
        files={"file": (source.name, source.read_bytes())},
    )
    assert response.status_code == 202
    assert intake.process_one()
    return REGISTER + "/" + response.json()["id"]


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("invalid-order", "invalid_order"),
        ("charge", "unexpected_charge"),
        ("partial", "duplicate_invoice"),
    ],
)
def test_local_hold(client, monkeypatch, name, kind):
    # A missing order or possible repeat needs a human check even without a model key.
    monkeypatch.setattr(
        investigation, "investigate", lambda *_: pytest.fail("Unexpected model call")
    )
    if kind == "duplicate_invoice":
        original = upload(client, name)
    path = upload(client, name)
    row = client.get(path).json()
    match = row["matching"]
    assert match["status"] == "hold"
    assert match["investigation_mode"] == "local"
    issue = next(i for i in match["issues"] if i["kind"] == kind)
    if kind == "unexpected_charge":
        assert Decimal(issue["actual"]) == 10
        assert [i["kind"] for i in match["issues"]] == [kind]
    if kind == "duplicate_invoice":
        assert issue["related_invoice_id"] == client.get(original).json()["id"]
    assert client.post(path + "/investigate").status_code == 202
    assert investigation.process_one()
    findings = client.get(path).json()["investigation"]["result"]
    assert findings["uncertain"] and findings["citations"][0]["id"] == row["id"]
    assert client.post(path + "/review", json={"action": "approve"}).status_code == 409
    assert (
        client.post(
            path + "/review", json={"action": "reject", "note": "Confirmed by reviewer"}
        ).status_code
        == 200
    )


@pytest.mark.parametrize("reference", [None, "PO-999"])
def test_correct_order(client, reference):
    # A replacement may retain its supplier invoice number while correcting the order.
    invoice = ordered()
    invoice.invoice_number = "DEMO-PARTIAL"
    invoice.po_number = reference
    match = submit(client, invoice)
    assert match["status"] == "hold" and match["issues"][0]["kind"] == "invalid_order"
    original = client.get(REGISTER).json()[0]
    corrected = upload(client, "partial", original["id"])
    assert client.get(corrected).json()["matching"]["status"] == "matched"


def test_duplicate_isolation_and_release(client):
    # A repeat still matters when both quantities would fit on the order.
    first = ordered()
    first.invoice_number = "inv-a"
    assert submit(client, first)["status"] == "matched"
    original = client.get(REGISTER).json()[0]
    assert submit(client, ordered())["issues"][0]["kind"] == "duplicate_invoice"
    held = next(i for i in client.get(REGISTER).json() if i["id"] != original["id"])
    with TestClient(app) as visitor:
        assert submit(visitor, ordered())["status"] == "matched"
        assert visitor.get(REGISTER + "/" + original["id"]).status_code == 404
    assert (
        client.post(
            REGISTER + "/" + original["id"] + "/review",
            json={"action": "reject", "note": "Wrong copy"},
        ).status_code
        == 200
    )
    updated = client.post(
        REGISTER + "/" + held["id"] + "/review", json={"action": "revalidate"}
    ).json()
    assert updated["matching"]["status"] == "matched"


def test_held_duplicate(client):
    # An unapproved invoice on hold also counts, even when the new copy changes the order.
    first = ordered()
    first.po_number = "PO-999"
    assert submit(client, first)["status"] == "hold"
    assert submit(client, ordered())["issues"][0]["kind"] == "duplicate_invoice"


def test_unexplained_total(client):
    # Arithmetic discrepancies alone do not prove a fee exists.
    data = ordered()
    data.net_total, data.gross_total = "110", "129"
    assert [i["kind"] for i in submit(client, data)["issues"]] == ["review"]


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="Requires PostgreSQL row locks")
def test_concurrent_repeats(client):
    # Finishing two extractions at once must reserve only one invoice.
    for _ in range(2):
        assert client.post(SAMPLE).status_code == 202
    jobs = [intake.claim(), intake.claim()]
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda job: intake.finish(job, data=ordered()), jobs))
    results = [row["matching"] for row in client.get(REGISTER).json()]
    assert sorted(result["status"] for result in results) == ["hold", "matched"]
    assert [issue["kind"] for result in results for issue in result["issues"]] == [
        "duplicate_invoice"
    ]


@pytest.mark.parametrize(
    "line_net,expected", [("110", {"unexpected_charge"}), ("108", {"unexpected_charge", "review"})]
)
def test_line_fee(client, line_net, expected):
    # A recorded fee explains only its own amount on the stated order line.
    invoice = ordered()
    invoice.charges = [Charge(amount="10", reason="Freight", line_number="1")]
    invoice.lines[0].net_amount = line_net
    invoice.net_total, invoice.vat_total, invoice.gross_total = "110", "20.90", "130.90"
    result = submit(client, invoice)
    assert {issue["kind"] for issue in result["issues"]} == expected
    assert result["status"] == "hold"
