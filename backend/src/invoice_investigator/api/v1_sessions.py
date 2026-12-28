"""Authenticate V1 anonymous requests and establish PostgreSQL row scope."""

import hashlib
import os
import secrets
from datetime import timedelta
from typing import Annotated

from fastapi import Depends, Request, Response
from sqlalchemy import select, text

from ..db.session import now
from ..db.v1.models import Session
from .dependencies import Database

TTL = timedelta(hours=2)


def invoice_session(request: Request, response: Response, db: Database) -> str:
    cookie = os.getenv("SESSION_COOKIE", "invoice_session")
    token = request.cookies.get(cookie)
    if token:
        sid = hashlib.sha256(token.encode()).hexdigest()
        if db.scalar(select(Session.id).where(Session.id == sid, Session.expires_at > now())):
            db.execute(
                text("SELECT set_config('invoice_investigator.session_id', :sid, true)"),
                {"sid": sid},
            )
            return sid
    token = secrets.token_urlsafe(32)
    sid = hashlib.sha256(token.encode()).hexdigest()
    db.add(Session(id=sid, expires_at=now() + TTL))
    db.flush()
    db.execute(
        text("SELECT set_config('invoice_investigator.session_id', :sid, true)"), {"sid": sid}
    )
    response.set_cookie(
        cookie,
        token,
        max_age=int(TTL.total_seconds()),
        httponly=True,
        secure=os.getenv("SECURE_COOKIES", "").lower() == "true",
        samesite="lax",
    )
    return sid


InvoiceSession = Annotated[str, Depends(invoice_session)]
