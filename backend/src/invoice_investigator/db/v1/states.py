from enum import StrEnum


class PurchaseOrderStatus(StrEnum):
    APPROVED = "approved"


class ValidationStatus(StrEnum):
    PENDING = "pending"
    MATCHED = "matched"
    EXCEPTION = "exception"


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class InvestigationStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    RESOLVED = "resolved"


class JobType(StrEnum):
    INVOICE_PROCESSING = "invoice_processing"
    INVESTIGATION = "investigation"


class JobStatus(StrEnum):
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
