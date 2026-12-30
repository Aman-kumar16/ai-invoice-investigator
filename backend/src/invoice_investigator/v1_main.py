"""V1 HTTP entry point for the migrated PostgreSQL database."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from .api.procurement import router
from .api.v1_invoices import router as invoices_router
from .db.session import engine
from .db.v1.models import Session


def create_app() -> FastAPI:
    app = FastAPI(title="AI Invoice Investigator V1", version="1.0.0")
    app.include_router(router)
    app.include_router(invoices_router)

    @app.get("/health", include_in_schema=False)
    def health():
        try:
            with engine().connect() as connection:
                connection.execute(select(Session.id).limit(0))
        except SQLAlchemyError:
            return JSONResponse({"status": "unavailable"}, status_code=503)
        return {"status": "ok"}

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        return JSONResponse({"detail": "Invalid request. Check the submitted fields."}, 422)

    @app.middleware("http")
    async def protect_requests(request: Request, call_next):
        if request.method == "POST" and request.headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({"detail": "Cross-site requests are not allowed."}, 403)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    return app


app = create_app()
