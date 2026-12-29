"""Read PDFs from private Supabase Storage."""

import os
from datetime import timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import quote

import httpx

from ..db.session import now

MAX_BYTES = 5 * 1024 * 1024


def retry_after(value: str | None):
    if not value:
        return None
    try:
        if value.isascii() and value.isdigit():
            return now() + timedelta(seconds=int(value))
        date = parsedate_to_datetime(value)
        return date if date.tzinfo else None
    except (ValueError, OverflowError):
        return None


def read_pdf(object_key: str) -> bytes:
    # Extraction also imports the storage client for PDF processing.
    from ..extraction.errors import ExtractionError, TransientExtractionError

    url = os.getenv("SUPABASE_URL", "").rstrip("/")
    secret_key = os.getenv("SUPABASE_SECRET_KEY", "").strip()
    key = secret_key or os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    bucket = os.getenv("INVOICE_STORAGE_BUCKET")
    if not (url.startswith("https://") and key and bucket):
        raise ExtractionError("Private invoice storage is not configured.")
    if any(segment in ("", ".", "..") for segment in object_key.split("/")):
        raise ExtractionError("Invalid invoice object key.")
    path = f"{quote(bucket, safe='')}/{quote(object_key, safe='/')}"
    headers = {"apikey": key}
    if not secret_key:
        headers["Authorization"] = f"Bearer {key}"
    try:
        with httpx.stream(
            "GET",
            f"{url}/storage/v1/object/authenticated/{path}",
            headers=headers,
            timeout=15,
        ) as response:
            if response.status_code in (408, 429) or response.status_code >= 500:
                raise TransientExtractionError(
                    "Invoice storage is temporarily unavailable.",
                    retry_at=retry_after(response.headers.get("Retry-After")),
                )
            if response.status_code != 200:
                raise ExtractionError("Invoice storage could not provide the PDF.")
            content = bytearray()
            for chunk in response.iter_bytes():
                content.extend(chunk)
                if len(content) > MAX_BYTES:
                    raise ExtractionError("Invoice PDF exceeds the size limit.")
            return bytes(content)
    except httpx.TransportError:
        raise TransientExtractionError("Invoice storage is temporarily unavailable.") from None
