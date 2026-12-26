"""Provide request transactions and resolve anonymous sessions."""

import hashlib
import os
import secrets
from datetime import timedelta
from typing import Annotated, Literal, cast

from fastapi import Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import DemoSession
from ..db.session import engine, now

SESSION_TTL = timedelta(hours=2)
COOKIE = os.getenv("SESSION_COOKIE", "invoice_session")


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
    same_site = cast(
        Literal["lax", "strict", "none"],
        os.getenv("SESSION_COOKIE_SAMESITE", "lax").lower(),
    )
    if same_site not in {"lax", "strict", "none"}:
        raise ValueError("SESSION_COOKIE_SAMESITE must be lax, strict, or none.")
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True,
        secure=os.getenv("SECURE_COOKIES", "").lower() == "true",
        samesite=same_site,
    )
    return sid


SessionId = Annotated[str, Depends(current_session)]
