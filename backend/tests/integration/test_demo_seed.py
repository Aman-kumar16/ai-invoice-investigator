import json
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from invoice_investigator.db.demo_seed import TABLES, seed
from invoice_investigator.db.models import Receipt, Supplier
from invoice_investigator.db.session import engine

FIXTURE = Path(__file__).parents[3] / "evals/datasets/development/seed/procurement.json"


def test_seed_twice(client):
    # The migration already supplies some rows. Two imports produce exactly one dataset.
    for _ in range(2):
        with Session(engine()) as db, db.begin():
            seed(db, FIXTURE)
    with Session(engine()) as db:
        assert [db.scalar(select(func.count()).select_from(t)) for t in TABLES] == [3, 6, 7, 8]
        assert db.get(Receipt, ("GR-004", "PO-004", "2")).quantity == 4


def test_conflicting_receipt(client, tmp_path):
    # A conflict in the final table must leave earlier tables untouched.
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    data["goods_receipts"][0]["quantity"] = "9"
    changed = tmp_path / "conflict.json"
    changed.write_text(json.dumps(data), encoding="utf-8")
    with Session(engine()) as db, db.begin():
        with pytest.raises(ValueError, match="goods_receipts"):
            seed(db, changed)
        assert db.get(Supplier, "SUP-002") is None
        assert db.get(Receipt, ("GR-001", "PO-001", "1")).quantity == 10


def test_extra_receipt(client, tmp_path):
    # Extra receipts invalidate a missing-receipt or partial-delivery scenario.
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    data["goods_receipts"].pop(0)
    changed = tmp_path / "missing.json"
    changed.write_text(json.dumps(data), encoding="utf-8")
    with Session(engine()) as db, db.begin(), pytest.raises(ValueError, match="goods_receipts"):
        seed(db, changed)


def test_decimal_precision(client, tmp_path):
    # Reject fees and prices that the database would silently round.
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    data["purchase_order_lines"][-1]["unit_price"] = "5.500000001"
    changed = tmp_path / "invalid.json"
    changed.write_text(json.dumps(data), encoding="utf-8")
    with Session(engine()) as db, db.begin():
        with pytest.raises(ValueError, match="Invalid decimal"):
            seed(db, changed)
