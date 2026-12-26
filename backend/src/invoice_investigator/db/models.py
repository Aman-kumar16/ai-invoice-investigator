"""Intake records. All database timestamps are UTC."""

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    LargeBinary,
    Numeric,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .session import Base, new_id, now


class GeminiUsage(Base):
    __tablename__ = "gemini_usage"

    id: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[date]
    daily_count: Mapped[int]
    recent_requests: Mapped[list[float]] = mapped_column(JSON)


class DemoSession(Base):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    last_served_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Supplier(Base):
    __tablename__ = "suppliers"

    id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    vat_id: Mapped[str | None] = mapped_column(unique=True)
    address: Mapped[str | None]


class InvoiceRecord(Base):
    __tablename__ = "invoices"

    id: Mapped[str] = mapped_column(primary_key=True, default=new_id)
    session_id: Mapped[str] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    filename: Mapped[str] = mapped_column(String(255))
    content: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    sample_id: Mapped[str | None]
    supplier_id: Mapped[str | None] = mapped_column(ForeignKey("suppliers.id"))
    invoice_number: Mapped[str | None]
    invoice_date: Mapped[date | None]
    payment_due_date: Mapped[date | None]
    currency: Mapped[str | None]
    po_number: Mapped[str | None]
    net_total: Mapped[Decimal | None] = mapped_column(Numeric(23, 8))
    vat_total: Mapped[Decimal | None] = mapped_column(Numeric(23, 8))
    gross_total: Mapped[Decimal | None] = mapped_column(Numeric(23, 8))
    validation_status: Mapped[str] = mapped_column(default="pending")
    matching: Mapped[dict | None] = mapped_column(JSON)
    extracted: Mapped[dict | None] = mapped_column(JSON)
    warnings: Mapped[list[str]] = mapped_column(JSON, default=list)
    decision: Mapped[str] = mapped_column(default="pending", server_default="pending")
    recipient: Mapped[str | None]
    demo_update: Mapped[str | None]
    replaces: Mapped[str | None] = mapped_column(ForeignKey("invoices.id", ondelete="SET NULL"))
    replaced_by: Mapped[str | None] = mapped_column(ForeignKey("invoices.id", ondelete="SET NULL"))
    history: Mapped[list["AuditEvent"]] = relationship(lazy="selectin", order_by="AuditEvent.id")
    investigation: Mapped["InvestigationRecord | None"] = relationship(lazy="selectin")
    job: Mapped["Job"] = relationship(lazy="joined", innerjoin=True)


class InvoiceLine(Base):
    __tablename__ = "invoice_lines"

    invoice_id: Mapped[str] = mapped_column(
        ForeignKey("invoices.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(primary_key=True)
    description: Mapped[str | None]
    po_line_number: Mapped[str | None]
    unit: Mapped[str | None]
    quantity: Mapped[Decimal | None] = mapped_column(Numeric(23, 8))
    unit_price: Mapped[Decimal | None] = mapped_column(Numeric(23, 8))
    net_amount: Mapped[Decimal | None] = mapped_column(Numeric(23, 8))
    vat_rate: Mapped[Decimal | None] = mapped_column(Numeric(23, 8))


class Job(Base):
    __tablename__ = "processing_jobs"

    invoice_id: Mapped[str] = mapped_column(
        ForeignKey("invoices.id", ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[str] = mapped_column(index=True, default="queued")
    attempts: Mapped[int] = mapped_column(default=0)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    error: Mapped[str | None]


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"

    number: Mapped[str] = mapped_column(primary_key=True)
    supplier_id: Mapped[str] = mapped_column(ForeignKey("suppliers.id"))
    currency: Mapped[str]
    issued_date: Mapped[date]
    status: Mapped[str]
    lines: Mapped[list["OrderLine"]] = relationship()


class OrderLine(Base):
    __tablename__ = "purchase_order_lines"

    po_number: Mapped[str] = mapped_column(ForeignKey("purchase_orders.number"), primary_key=True)
    number: Mapped[str] = mapped_column(primary_key=True)
    description: Mapped[str]
    quantity: Mapped[Decimal] = mapped_column(Numeric(23, 8))
    unit: Mapped[str]
    unit_price: Mapped[Decimal] = mapped_column(Numeric(23, 8))
    receipts: Mapped[list["Receipt"]] = relationship(lazy="selectin")


class Receipt(Base):
    """One row per goods receipt and purchase order line."""

    __tablename__ = "goods_receipts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["po_number", "line_number"],
            ["purchase_order_lines.po_number", "purchase_order_lines.number"],
        ),
    )

    receipt_id: Mapped[str] = mapped_column(primary_key=True)
    po_number: Mapped[str] = mapped_column(primary_key=True)
    line_number: Mapped[str] = mapped_column(primary_key=True)
    received_date: Mapped[date]
    quantity: Mapped[Decimal] = mapped_column(Numeric(23, 8))
    unit: Mapped[str]


class InvestigationRecord(Base):
    __tablename__ = "investigations"
    invoice_id: Mapped[str] = mapped_column(
        ForeignKey("invoices.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    available_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(default="queued", index=True)
    result: Mapped[dict | None] = mapped_column(JSON)
    error: Mapped[str | None]


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[str] = mapped_column(
        ForeignKey("invoices.id", ondelete="CASCADE"), index=True
    )
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    actor: Mapped[str]
    action: Mapped[str]
    note: Mapped[str | None]
    details: Mapped[dict] = mapped_column(JSON, default=dict)
