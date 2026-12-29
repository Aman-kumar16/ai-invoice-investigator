"""The V1 database schema. Decimal values are exact and timestamps are timezone-aware."""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import ClassVar

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from ..session import new_id
from .states import (
    ApprovalStatus,
    InvestigationStatus,
    JobStatus,
    JobType,
    PurchaseOrderStatus,
    ValidationStatus,
)


class Base(DeclarativeBase):
    type_annotation_map: ClassVar = {Decimal: Numeric(23, 8), datetime: DateTime(timezone=True)}


def state_type(enum: type[StrEnum], constraint_name: str) -> Enum:
    return Enum(
        enum,
        values_callable=lambda members: [member.value for member in members],
        native_enum=False,
        create_constraint=True,
        validate_strings=True,
        name=constraint_name,
    )


class Supplier(Base):
    __tablename__ = "suppliers"

    id: Mapped[str] = mapped_column(primary_key=True, default=new_id)
    name: Mapped[str]
    vat_id: Mapped[str | None] = mapped_column(unique=True)
    address: Mapped[str | None]


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    __table_args__ = (
        UniqueConstraint("id", "supplier_id", name="uq_purchase_orders_id_supplier_id"),
    )

    id: Mapped[str] = mapped_column(primary_key=True, default=new_id)
    po_number: Mapped[str] = mapped_column(unique=True)
    supplier_id: Mapped[str] = mapped_column(ForeignKey("suppliers.id"), index=True)
    currency: Mapped[str]
    issued_date: Mapped[date]
    status: Mapped[PurchaseOrderStatus] = mapped_column(
        state_type(PurchaseOrderStatus, "ck_purchase_orders_status"),
        server_default=PurchaseOrderStatus.APPROVED,
    )

    supplier: Mapped[Supplier] = relationship()
    lines: Mapped[list["PurchaseOrderLine"]] = relationship(back_populates="purchase_order")


class PurchaseOrderLine(Base):
    __tablename__ = "purchase_order_lines"
    __table_args__ = (
        UniqueConstraint("purchase_order_id", "line_reference", name="uq_po_lines_order_reference"),
    )

    id: Mapped[str] = mapped_column(primary_key=True, default=new_id)
    purchase_order_id: Mapped[str] = mapped_column(ForeignKey("purchase_orders.id"))
    line_reference: Mapped[str]
    item_name: Mapped[str]
    quantity: Mapped[Decimal]
    unit_price: Mapped[Decimal]
    unit_of_measure: Mapped[str]

    purchase_order: Mapped[PurchaseOrder] = relationship(back_populates="lines")
    receipts: Mapped[list["GoodsReceipt"]] = relationship(back_populates="purchase_order_line")


class GoodsReceipt(Base):
    __tablename__ = "goods_receipts"

    id: Mapped[str] = mapped_column(primary_key=True, default=new_id)
    purchase_order_line_id: Mapped[str] = mapped_column(
        ForeignKey("purchase_order_lines.id"), index=True
    )
    received_quantity: Mapped[Decimal]
    received_date: Mapped[date]

    purchase_order_line: Mapped[PurchaseOrderLine] = relationship(back_populates="receipts")


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(primary_key=True, default=new_id)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(index=True)
    last_served_at: Mapped[datetime | None]


class Invoice(Base):
    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint(
            "jsonb_typeof(additional_charges) = 'array' "
            "AND NOT jsonb_path_exists(additional_charges, "
            '\'$[*] ? (@.type() != "object" || '
            '!(exists(@.description)) || @.description.type() != "string" || '
            '!(exists(@.amount)) || @.amount.type() != "number")\')',
            name="ck_invoices_additional_charges",
        ),
        CheckConstraint(
            "purchase_order_id IS NULL OR supplier_id IS NOT NULL",
            name="ck_invoices_po_requires_supplier",
        ),
        ForeignKeyConstraint(
            ["purchase_order_id", "supplier_id"],
            ["purchase_orders.id", "purchase_orders.supplier_id"],
            name="fk_invoices_po_supplier",
        ),
    )

    id: Mapped[str] = mapped_column(primary_key=True, default=new_id)
    session_id: Mapped[str] = mapped_column(
        ForeignKey("sessions.id", ondelete="CASCADE"), index=True
    )
    invoice_number: Mapped[str | None]
    po_number: Mapped[str | None]
    purchase_order_id: Mapped[str | None] = mapped_column(index=True)
    supplier_name: Mapped[str | None]
    supplier_vat_id: Mapped[str | None]
    supplier_id: Mapped[str | None] = mapped_column(ForeignKey("suppliers.id"), index=True)
    invoice_date: Mapped[date | None]
    due_date: Mapped[date | None]
    currency: Mapped[str | None]
    net_amount: Mapped[Decimal | None]
    tax_amount: Mapped[Decimal | None]
    gross_amount: Mapped[Decimal | None]
    additional_charges: Mapped[list[dict]] = mapped_column(
        JSONB(none_as_null=True), server_default=text("'[]'::jsonb")
    )
    validation_status: Mapped[ValidationStatus] = mapped_column(
        state_type(ValidationStatus, "ck_invoices_validation_status"),
        server_default=ValidationStatus.PENDING,
    )
    approval_status: Mapped[ApprovalStatus] = mapped_column(
        state_type(ApprovalStatus, "ck_invoices_approval_status"),
        server_default=ApprovalStatus.PENDING,
    )
    validation_results: Mapped[list | dict | None] = mapped_column(JSONB(none_as_null=True))
    file_name: Mapped[str]
    file_path: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class InvoiceLine(Base):
    __tablename__ = "invoice_lines"

    id: Mapped[str] = mapped_column(primary_key=True, default=new_id)
    invoice_id: Mapped[str] = mapped_column(
        ForeignKey("invoices.id", ondelete="CASCADE"), index=True
    )
    purchase_order_line_id: Mapped[str | None] = mapped_column(
        ForeignKey("purchase_order_lines.id"), index=True
    )
    po_line_reference: Mapped[str | None]
    item_name: Mapped[str | None]
    quantity: Mapped[Decimal | None]
    unit_of_measure: Mapped[str | None]
    unit_price: Mapped[Decimal | None]
    net_amount: Mapped[Decimal | None]
    vat_rate: Mapped[Decimal | None]


class Investigation(Base):
    __tablename__ = "investigations"

    id: Mapped[str] = mapped_column(primary_key=True, default=new_id)
    invoice_id: Mapped[str] = mapped_column(
        ForeignKey("invoices.id", ondelete="CASCADE"), unique=True
    )
    status: Mapped[InvestigationStatus] = mapped_column(
        state_type(InvestigationStatus, "ck_investigations_status"),
        server_default=InvestigationStatus.PENDING,
    )
    findings: Mapped[str | None]
    evidence: Mapped[list | dict | None] = mapped_column(JSONB(none_as_null=True))
    recommendation: Mapped[str | None]
    resolution_notes: Mapped[str | None]
    resolved_at: Mapped[datetime | None]


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[str] = mapped_column(
        ForeignKey("invoices.id", ondelete="CASCADE"), index=True
    )
    event_type: Mapped[str]
    details: Mapped[dict] = mapped_column(JSONB, default=dict, server_default="{}")
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Email(Base):
    __tablename__ = "emails"
    __table_args__ = (
        ForeignKeyConstraint(
            ["purchase_order_id", "supplier_id"],
            ["purchase_orders.id", "purchase_orders.supplier_id"],
            name="fk_emails_po_supplier",
        ),
        Index("ix_emails_thread_sent_at", "thread_id", "sent_at"),
        Index("ix_emails_supplier_sent_at", "supplier_id", "sent_at"),
    )

    id: Mapped[str] = mapped_column(primary_key=True, default=new_id)
    thread_id: Mapped[str]
    supplier_id: Mapped[str] = mapped_column(ForeignKey("suppliers.id"))
    purchase_order_id: Mapped[str | None] = mapped_column(index=True)
    sender: Mapped[str]
    recipient: Mapped[str]
    subject: Mapped[str]
    body: Mapped[str]
    sent_at: Mapped[datetime]


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"
    __table_args__ = (Index("ix_processing_jobs_status_available_at", "status", "available_at"),)

    invoice_id: Mapped[str] = mapped_column(
        ForeignKey("invoices.id", ondelete="CASCADE"), primary_key=True
    )
    job_type: Mapped[JobType] = mapped_column(
        state_type(JobType, "ck_processing_jobs_job_type"),
        server_default=JobType.INVOICE_PROCESSING,
    )
    status: Mapped[JobStatus] = mapped_column(
        state_type(JobStatus, "ck_processing_jobs_status"), server_default=JobStatus.QUEUED
    )
    attempts: Mapped[int] = mapped_column(server_default="0")
    available_at: Mapped[datetime] = mapped_column(server_default=func.now())
    error: Mapped[str | None]
    claim_token: Mapped[str | None]


class GeminiUsage(Base):
    __tablename__ = "gemini_usage"

    id: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[date]
    daily_count: Mapped[int]
    recent_requests: Mapped[list[float]] = mapped_column(JSON)
