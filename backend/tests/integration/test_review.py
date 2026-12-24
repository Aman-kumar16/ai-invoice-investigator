"""Exercise review through the public endpoints and real intake worker."""

import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from invoice_investigator.jobs import intake, investigation
from invoice_investigator.main import app

from .helpers import REGISTER, SAMPLE, ordered

INPUTS = Path(__file__).parents[3] / "evals/datasets/development/inputs"


def upload(client, name, *, replaces=None, expected=202):
    path = INPUTS / f"{name}.xml"
    response = client.post(
        REGISTER,
        params={"replaces": replaces} if replaces else {},
        files={"file": (path.name, path.read_bytes())},
    )
    assert response.status_code == expected, response.text
    if expected == 202:
        assert intake.process_one()
        return REGISTER + "/" + response.json()["id"]


def review(client, path, action, *, expected=200, **fields):
    response = client.post(path + "/review", json={"action": action, **fields})
    assert response.status_code == expected, response.text
    return response.json()


def test_receipt_resolution(client):
    # Escalation alone cannot lift a hold, and a successful update still needs approval.
    path = upload(client, "waiting")
    initial = client.get(path).json()["review"]
    assert initial["resolution"] == "open"
    assert initial["available_update"] == "receiving"
    review(client, path, "approve", expected=409)
    review(client, path, "apply_update", expected=409)
    escalated = review(client, path, "escalate", recipient="receiving", note="Confirm delivery")
    assert escalated["review"]["resolution"] == "awaiting_action"
    assert escalated["review"]["recipient"] == "receiving"
    assert review(client, path, "revalidate")["matching"]["status"] == "hold"
    resolved = review(client, path, "apply_update")
    assert resolved["matching"]["status"] == "matched"
    assert resolved["review"]["resolution"] == "resolved"
    assert resolved["review"]["decision"] == "pending"
    review(client, path, "apply_update", expected=409)
    approved = review(client, path, "approve")["review"]
    assert approved["decision"] == "approved"
    review(client, path, "reject", note="Too late", expected=409)
    review(client, path, "approve", expected=409)
    review(client, path, "note", note="Archived")
    saved = client.get(path).json()["review"]
    assert saved["decision"] == "approved"
    history = saved["history"]
    assert history[: len(initial["history"])] == initial["history"]
    assert initial["history"] and all(event["actor"] and event["at"] for event in history)
    assert [event["note"] for event in history if event["note"]] == ["Confirm delivery", "Archived"]
    with TestClient(app) as visitor:
        other = upload(visitor, "waiting")
        assert visitor.get(other).json()["matching"]["status"] == "hold"


def test_price_update_does_not_override_quantity(client):
    # A procurement response resolves only the price and survives a second revalidation.
    partial = upload(client, "partial")
    path = REGISTER + "/" + client.post(SAMPLE).json()["id"]
    invoice = ordered(10)
    invoice.lines[0].unit_price = "120"
    invoice.net_total = invoice.lines[0].net_amount = "1200"
    invoice.vat_total = "228"
    invoice.gross_total = "1428"
    intake.finish(intake.claim(), data=invoice)
    review(client, path, "escalate", recipient="procurement", note="Check agreed price")
    updated = review(client, path, "apply_update")
    assert updated["matching"]["status"] == "hold"
    assert [issue["kind"] for issue in updated["matching"]["issues"]] == ["quantity_mismatch"]
    review(client, path, "approve", expected=409)
    review(client, partial, "reject", note="Duplicate billing")
    assert review(client, path, "revalidate")["matching"]["status"] == "matched"


def test_rejection_releases_quantity(client, monkeypatch):
    # A rejected allocation disappears from evidence and a later recheck can use it.
    first = upload(client, "partial")
    # Use a distinct number so this exercises quantity history, not a duplicate.
    second = REGISTER + "/" + client.post(SAMPLE).json()["id"]
    intake.finish(intake.claim(), data=ordered(6))
    assert client.get(second).json()["matching"]["status"] == "hold"
    review(client, first, "escalate", recipient="supplier", note="Check", expected=409)
    review(client, first, "revalidate", expected=409)
    rejected = review(client, first, "reject", note="Wrong invoice")
    assert rejected["review"]["decision"] == "rejected"
    review(client, first, "approve", expected=409)
    snapshots = []

    def capture(facts, evidence):
        snapshots.append(evidence["history"])

    monkeypatch.setattr(investigation, "investigate", capture)
    assert client.post(second + "/investigate").status_code == 202
    assert investigation.process_one()
    assert snapshots == [[]]
    result = review(client, second, "revalidate")
    assert result["matching"]["status"] == "matched"
    assert result["review"]["decision"] == "pending"
    assert result["review"]["resolution"] == "resolved"


def test_invalid_review(client):
    # Bad commands must leave the entire review, including the audit log, unchanged.
    path = upload(client, "waiting")
    before = client.get(path).json()["review"]
    review(client, path, "note", note=" ", expected=422)
    review(client, path, "note", note="a" * 1001, expected=422)
    review(client, path, "reject", expected=422)
    review(client, path, "escalate", note="Check", expected=422)
    review(client, path, "escalate", recipient="supplier", expected=422)
    review(client, path, "note", note="Check", recipient="supplier", expected=422)
    review(client, path, "override", expected=422)
    assert client.get(path).json()["review"] == before


def test_replacement(client):
    # A linked correction preserves the original and prevents a second replacement.
    path = upload(client, "over")
    original = client.get(path).json()
    key = original["id"]
    with TestClient(app) as stranger:
        review(stranger, path, "reject", note="Unauthorized", expected=404)
        upload(stranger, "partial", replaces=key, expected=404)
    corrected = upload(client, "partial", replaces=key)
    replacement = client.get(corrected).json()
    assert replacement["review"]["replaces"] == key
    assert replacement["matching"]["status"] == "matched"
    previous = client.get(path).json()
    assert previous["review"]["decision"] == "superseded"
    assert previous["review"]["replaced_by"] == replacement["id"]
    assert previous["data"] == original["data"]
    assert previous["matching"] == original["matching"]
    assert client.post(path + "/investigate").status_code == 409
    upload(client, "partial", replaces=key, expected=409)
    upload(client, "partial", replaces=replacement["id"], expected=409)


def test_failed_replacement(client):
    # A malformed correction must not close the original or prevent another upload.
    path = upload(client, "over")
    key = client.get(path).json()["id"]
    failed = client.post(
        REGISTER,
        params={"replaces": key},
        files={"file": ("unreadable.xml", b"<broken")},
    )
    assert failed.status_code == 202
    assert intake.process_one()
    assert client.get(REGISTER + "/" + failed.json()["id"]).json()["status"] == "failed"
    assert client.get(path).json()["review"]["decision"] == "pending"
    upload(client, "partial", replaces=key)


def test_pending_work(client):
    # A queued investigation permits notes but blocks changes to its inputs.
    path = upload(client, "over")
    key = client.get(path).json()["id"]
    assert client.post(path + "/investigate").status_code == 202
    review(client, path, "note", note="Checking")
    review(client, path, "reject", note="Too soon", expected=409)
    review(client, path, "revalidate", expected=409)
    upload(client, "partial", replaces=key, expected=409)


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="Requires PostgreSQL row locks")
def test_competing_decisions(client):
    # Two reviewers cannot both close the same matched invoice.
    path = upload(client, "partial")
    ready = Barrier(2)

    def submit(action):
        ready.wait(timeout=10)
        return client.post(
            path + "/review", json={"action": action, "note": "Final decision"}
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(submit, ["approve", "reject"])) == [200, 409]
    history = client.get(path).json()["review"]["history"]
    assert sum(event["action"] in ("approve", "reject") for event in history) == 1


def test_replacement_in_progress(client):
    # Do not lose the old invoice to a second correction or a racing terminal decision.
    path = upload(client, "over")
    key = client.get(path).json()["id"]
    response = client.post(
        REGISTER,
        params={"replaces": key},
        files={"file": ("partial.xml", (INPUTS / "partial.xml").read_bytes())},
    )
    assert response.status_code == 202
    upload(client, "partial", replaces=key, expected=409)
    review(client, path, "reject", note="Late decision", expected=409)
    assert intake.process_one()
    assert client.get(path).json()["review"]["decision"] == "superseded"
