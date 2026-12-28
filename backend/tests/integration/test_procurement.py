"""Exercise the procurement HTTP contract against migrated PostgreSQL."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from invoice_investigator.db.session import engine
from invoice_investigator.v1_main import app

from .test_v1_database import database, seeded

__all__ = ["database", "seeded"]


@pytest.fixture
def procurement_client(seeded, monkeypatch):
    test_engine, schema = seeded
    url = test_engine.url.update_query_dict({"options": f"-csearch_path={schema}"})
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    engine.cache_clear()
    try:
        with TestClient(app) as client:
            yield client
    finally:
        engine().dispose()
        engine.cache_clear()


def test_suppliers_are_shared_and_sorted(procurement_client, seeded):
    # Read the shared catalogue without a session cookie.
    response = procurement_client.get("/api/v1/suppliers")
    assert response.status_code == 200
    assert [supplier["id"] for supplier in response.json()] == ["SUP-003", "SUP-002", "SUP-001"]
    assert "set-cookie" not in response.headers
    with seeded[0].connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM sessions")) == 0


def test_purchase_orders_can_be_browsed_by_supplier(procurement_client):
    # Browse seeded orders and resolve their supplier using internal IDs.
    prefix = "/api/v1"
    response = procurement_client.get(f"{prefix}/purchase-orders")
    assert response.status_code == 200
    assert [row["po_number"] for row in response.json()] == [
        f"PO-{index:03d}" for index in range(1, 11)
    ]
    response = procurement_client.get(
        f"{prefix}/purchase-orders", params={"supplier_id": "SUP-001"}
    )
    assert response.status_code == 200
    assert response.json()
    assert {row["supplier_id"] for row in response.json()} == {"SUP-001"}
    assert (
        procurement_client.get(
            f"{prefix}/purchase-orders", params={"supplier_id": "missing"}
        ).json()
        == []
    )
    assert procurement_client.get(f"{prefix}/purchase-orders/po-001").json() == {
        "id": "po-001",
        "po_number": "PO-001",
        "supplier_id": "SUP-001",
        "currency": "EUR",
        "issued_date": "2026-12-01",
        "status": "approved",
    }
    assert procurement_client.get(f"{prefix}/suppliers/SUP-001").json() == {
        "id": "SUP-001",
        "name": "Demo Technik GmbH",
        "vat_id": "DE000000001",
        "address": "Musterweg 10, 70565 Stuttgart, Deutschland",
    }
    for path in ("suppliers/missing", "purchase-orders/missing"):
        response = procurement_client.get(f"{prefix}/{path}")
        assert response.status_code == 404
        assert isinstance(response.json()["detail"], str)


def test_order_lines_and_receipts_follow_verified_relationships(procurement_client):
    # Follow the order-line-receipt chain and compare both receipt collection interfaces.
    prefix = "/api/v1"
    response = procurement_client.get(f"{prefix}/purchase-orders/po-010/lines")
    assert response.status_code == 200
    lines = response.json()
    assert [row["line_reference"] for row in lines] == ["1", "2"]
    assert lines[1] == {
        "id": "pol-010-b",
        "purchase_order_id": "po-010",
        "line_reference": "2",
        "item_name": "Business laptop 14-inch",
        "quantity": "4.00000000",
        "unit_price": "780.00000000",
        "unit_of_measure": "C62",
    }

    response = procurement_client.get(f"{prefix}/purchase-order-lines/pol-003/goods-receipts")
    assert response.status_code == 200
    assert response.json() == [
        {
            "id": "gr-003-1",
            "purchase_order_line_id": "pol-003",
            "received_quantity": "60.00000000",
            "received_date": "2026-12-06",
        },
        {
            "id": "gr-003-2",
            "purchase_order_line_id": "pol-003",
            "received_quantity": "40.00000000",
            "received_date": "2026-12-08",
        },
    ]

    response = procurement_client.get(f"{prefix}/goods-receipts")
    assert response.status_code == 200
    receipts = response.json()
    assert len(receipts) == 11
    keys = [(row["received_date"], row["id"]) for row in receipts]
    assert keys == sorted(keys)

    response = procurement_client.get(
        f"{prefix}/goods-receipts", params={"purchase_order_id": "po-010"}
    )
    assert response.status_code == 200
    assert [row["purchase_order_line_id"] for row in response.json()] == ["pol-010", "pol-010-b"]
    for path in (
        "purchase-order-lines/pol-006/goods-receipts",
        "goods-receipts?purchase_order_id=po-006",
        "goods-receipts?purchase_order_id=missing",
    ):
        response = procurement_client.get(f"{prefix}/{path}")
        assert response.status_code == 200
        assert response.json() == []
    for path in ("purchase-orders/missing/lines", "purchase-order-lines/missing/goods-receipts"):
        assert procurement_client.get(f"{prefix}/{path}").status_code == 404
    assert procurement_client.post(f"{prefix}/goods-receipts", json={}).status_code == 405
