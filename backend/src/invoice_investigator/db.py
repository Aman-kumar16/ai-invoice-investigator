"""Intake records. All database timestamps are UTC."""

import os
from datetime import UTC, date, datetime
from decimal import Decimal
from functools import lru_cache
from uuid import uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, LargeBinary, Numeric, String, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def now() -> datetime:
    return datetime.now(UTC)


def new_id() -> str:
    return str(uuid4())


@lru_cache
def engine():
    return create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True, hide_parameters=True)


class Base(DeclarativeBase):
    pass


class DemoSession(Base):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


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
    extracted: Mapped[dict | None] = mapped_column(JSON)
    warnings: Mapped[list[str]] = mapped_column(JSON, default=list)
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
