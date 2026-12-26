from datetime import datetime


class ExtractionError(ValueError):
    """Safe explanation for a failed invoice extraction."""


class TransientExtractionError(ExtractionError):
    """Temporary failure eligible for a bounded worker retry."""


class ExtractionDeferred(ExtractionError):
    """The provider was never called, so the existing job can wait safely."""

    def __init__(self, retry_at: datetime):
        super().__init__("Waiting for Gemini capacity.")
        self.retry_at = retry_at
