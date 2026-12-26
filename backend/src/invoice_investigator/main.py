"""FastAPI application and request safeguards."""

import os

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select

from .api.dependencies import Database
from .api.routes import api
from .db.models import DemoSession
from .invoices.intake import MAX_SIZE

app = FastAPI(title="AI Invoice Investigator", version="0.6.0")
ALLOWED_ORIGINS = {
    origin.strip().rstrip("/")
    for origin in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
}
if ALLOWED_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=sorted(ALLOWED_ORIGINS),
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return JSONResponse({"detail": "Invalid request. Check the submitted fields."}, 422)


@app.middleware("http")
async def restrict_requests(request: Request, call_next):
    if request.method == "POST":
        origin = request.headers.get("origin", "").rstrip("/")
        if (
            request.headers.get("sec-fetch-site") == "cross-site"
            and origin not in ALLOWED_ORIGINS
        ):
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
    result.headers["X-Content-Type-Options"] = "nosniff"
    result.headers["Referrer-Policy"] = "no-referrer"
    result.headers["X-Frame-Options"] = "DENY"
    return result


@app.get("/health")
def health(db: Database):
    db.execute(select(DemoSession.id).limit(1))
    return {"ok": True}


app.include_router(api)
