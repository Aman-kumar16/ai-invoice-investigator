"""HTTP contract for V1 procurement records."""

from datetime import date
from decimal import Decimal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict

from ..db.v1.models import PurchaseOrder, PurchaseOrderLine, Supplier
from ..db.v1.states import PurchaseOrderStatus
from ..procurement import queries
from .dependencies import Database

router = APIRouter(prefix="/api/v1", tags=["Procurement"])


class SupplierResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    vat_id: str | None
    address: str | None


class PurchaseOrderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    po_number: str
    supplier_id: str
    currency: str
    issued_date: date
    status: PurchaseOrderStatus


class PurchaseOrderLineResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    purchase_order_id: str
    line_reference: str
    item_name: str
    quantity: Decimal
    unit_price: Decimal
    unit_of_measure: str


class GoodsReceiptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    purchase_order_line_id: str
    received_quantity: Decimal
    received_date: date


@router.get("/suppliers", response_model=list[SupplierResponse])
def list_suppliers(db: Database):
    return queries.suppliers(db)


@router.get("/suppliers/{supplier_id}", response_model=SupplierResponse)
def get_supplier(supplier_id: str, db: Database):
    supplier = db.get(Supplier, supplier_id)
    if supplier is None:
        raise HTTPException(404, "Supplier not found.")
    return supplier


@router.get("/purchase-orders", response_model=list[PurchaseOrderResponse])
def list_purchase_orders(db: Database, supplier_id: str | None = None):
    return queries.purchase_orders(db, supplier_id)


@router.get("/purchase-orders/{purchase_order_id}", response_model=PurchaseOrderResponse)
def get_purchase_order(purchase_order_id: str, db: Database):
    order = db.get(PurchaseOrder, purchase_order_id)
    if order is None:
        raise HTTPException(404, "Purchase order not found.")
    return order


@router.get(
    "/purchase-orders/{purchase_order_id}/lines",
    response_model=list[PurchaseOrderLineResponse],
)
def list_order_lines(purchase_order_id: str, db: Database):
    get_purchase_order(purchase_order_id, db)
    return queries.order_lines(db, purchase_order_id)


@router.get(
    "/purchase-order-lines/{purchase_order_line_id}/goods-receipts",
    response_model=list[GoodsReceiptResponse],
)
def list_line_receipts(purchase_order_line_id: str, db: Database):
    if db.get(PurchaseOrderLine, purchase_order_line_id) is None:
        raise HTTPException(404, "Purchase order line not found.")
    return queries.goods_receipts(db, line_id=purchase_order_line_id)


@router.get("/goods-receipts", response_model=list[GoodsReceiptResponse])
def list_goods_receipts(db: Database, purchase_order_id: str | None = None):
    return queries.goods_receipts(db, purchase_order_id=purchase_order_id)
