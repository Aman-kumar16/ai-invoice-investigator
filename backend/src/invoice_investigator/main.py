"""Session-scoped HTTP operations for invoice intake."""

import hashlib
import os
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import DemoSession, InvestigationRecord, InvoiceRecord, Job, engine, now
from .evidence import SAMPLES, sample_directory
from .schemas import Investigation, InvoiceData, MatchingResult

app = FastAPI(title="AI Invoice Investigator", version="0.3.0")
api = APIRouter(prefix="/api/v1")
MAX_SIZE = 5 * 1024**2
SESSION_TTL = timedelta(hours=2)
COOKIE = os.getenv("SESSION_COOKIE", "invoice_session")


class Invoice(BaseModel):
    id: str
    filename: str
    created_at: datetime
    status: Literal["queued", "processing", "completed", "failed"]
    error: str | None
    supplier_id: str | None
    warnings: list[str]
    data: InvoiceData | None
    matching: MatchingResult | None
    investigation: Investigation | None


def view(row: InvoiceRecord) -> Invoice:
    return Invoice.model_validate(
        {
            "id": row.id,
            "filename": row.filename,
            "created_at": row.created_at.replace(tzinfo=UTC),
            "status": row.job.status,
            "error": row.job.error,
            "supplier_id": row.supplier_id,
            "warnings": row.warnings,
            "data": row.extracted,
            "matching": row.matching,
            "investigation": row.investigation,
        }
    )


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return JSONResponse({"detail": "Invalid request. Check the submitted fields."}, 422)


@app.middleware("http")
async def restrict_requests(request: Request, call_next):
    if request.method == "POST":
        if request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({"detail": "Cross-site requests are not allowed."}, 403)
        if request.url.path.rstrip("/").endswith("/invoices"):
            length = request.headers.get("content-length", "")
            if (
                not length.isascii()
                or not length.isdigit()
                or "transfer-encoding" in request.headers
            ):
                return JSONResponse({"detail": "Content-Length required."}, 411)
            if len(length) > 9 or int(length) > MAX_SIZE + 65536:
                return JSONResponse({"detail": "Maximum file size is 5 MiB."}, 413)
    result = await call_next(request)
    result.headers["Cache-Control"] = "no-store"
    return result


def database():
    with Session(engine()) as db, db.begin():
        yield db


Database = Annotated[Session, Depends(database, scope="function")]


def current_session(request: Request, response: Response, db: Database) -> str:
    token = request.cookies.get(COOKIE)
    if token:
        existing = db.scalar(
            select(DemoSession.id).where(
                DemoSession.id == hashlib.sha256(token.encode()).hexdigest(),
                DemoSession.expires_at > now(),
            )
        )
        if existing:
            return existing
    token = secrets.token_urlsafe(32)
    sid = hashlib.sha256(token.encode()).hexdigest()
    db.add(DemoSession(id=sid, expires_at=now() + SESSION_TTL))
    db.flush()
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True,
        secure=os.getenv("SECURE_COOKIES", "").lower() == "true",
        samesite="lax",
    )
    return sid


SessionId = Annotated[str, Depends(current_session)]


@app.get("/health")
def health(db: Database):
    db.execute(select(DemoSession.id).limit(1))
    return {"ok": True}


@api.get("/invoices")
def list_invoices(db: Database, sid: SessionId) -> list[Invoice]:
    rows = db.scalars(
        select(InvoiceRecord)
        .where(InvoiceRecord.session_id == sid)
        .order_by(InvoiceRecord.created_at.desc())
    )
    return [view(row) for row in rows]


@api.get("/invoices/{invoice_id}")
def get_invoice(invoice_id: UUID, db: Database, sid: SessionId) -> Invoice:
    row = db.scalar(
        select(InvoiceRecord).where(
            InvoiceRecord.id == str(invoice_id), InvoiceRecord.session_id == sid
        )
    )
    if row is None:
        raise HTTPException(404, "Invoice not found.")
    return view(row)


def enqueue(db: Session, sid: str, filename: str, content: bytes, sample_id=None) -> Invoice:
    if len(content) > MAX_SIZE:
        raise HTTPException(413, "Maximum file size is 5 MiB.")
    suffix = Path(filename).suffix.lower()
    xml = content.removeprefix(b"\xef\xbb\xbf").lstrip()
    if not (
        (suffix == ".pdf" and content.startswith(b"%PDF-"))
        or (suffix == ".xml" and xml.startswith(b"<"))
    ):
        raise HTTPException(415, "Choose a PDF or XML invoice with a matching file extension.")
    db.execute(select(DemoSession.id).filter_by(id=sid).with_for_update())
    count = db.execute(
        select(func.count()).select_from(InvoiceRecord).filter_by(session_id=sid)
    ).scalar_one()
    if count >= 20:
        raise HTTPException(429, "Session limit reached (20 invoices).")
    row = InvoiceRecord(
        session_id=sid, filename=filename, content=content, sample_id=sample_id, job=Job()
    )
    db.add(row)
    db.flush()
    return view(row)


@api.post("/invoices", status_code=202)
def upload(file: UploadFile, db: Database, sid: SessionId) -> Invoice:
    name = (file.filename or "").replace("\\", "/").split("/")[-1].strip()
    if len(name) > 255 or not name.isprintable():
        raise HTTPException(400, "Invalid filename.")
    return enqueue(db, sid, name, file.file.read(MAX_SIZE + 1))


@api.post("/samples/{case_id}", status_code=202)
def sample(case_id: str, db: Database, sid: SessionId) -> Invoice:
    if case_id not in SAMPLES:
        raise HTTPException(404, "Sample not found.")
    directory = sample_directory()
    try:
        content = (directory / "invoice.pdf").read_bytes()
    except OSError:
        raise HTTPException(503, "Sample temporarily unavailable.") from None
    return enqueue(db, sid, f"{case_id}.pdf", content, case_id)


@api.post("/invoices/{invoice_id}/investigate", status_code=202)
def investigate_invoice(invoice_id: UUID, db: Database, sid: SessionId) -> Invoice:
    row = db.scalar(
        select(InvoiceRecord)
        .where(InvoiceRecord.id == str(invoice_id), InvoiceRecord.session_id == sid)
        .with_for_update(of=InvoiceRecord)
    )
    if row is None:
        raise HTTPException(404, "Invoice not found.")
    if row.job.status != "completed" or row.validation_status != "hold":
        raise HTTPException(409, "Only held invoices can be investigated.")
    if row.investigation is None:
        row.investigation = InvestigationRecord()
        db.flush()
    return view(row)


app.include_router(api)
