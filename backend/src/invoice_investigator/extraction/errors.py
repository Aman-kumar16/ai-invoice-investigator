class ExtractionError(ValueError):
    """Safe explanation for a failed invoice extraction."""


class TransientExtractionError(ExtractionError):
    """Temporary failure eligible for a bounded worker retry."""
