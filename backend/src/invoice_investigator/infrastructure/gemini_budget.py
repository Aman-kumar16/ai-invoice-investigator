"""Reserve Gemini calls across all workers before sending requests."""

import os

from sqlalchemy import update
from sqlalchemy.orm import Session

from ..db.models import GeminiUsage
from ..db.session import engine, now


class GeminiLimitReached(Exception):
    """A safe message for work that was blocked before calling Gemini."""


def reserve_request() -> None:
    daily_limit = int(os.getenv("GEMINI_DAILY_REQUEST_LIMIT", "200"))
    minute_limit = int(os.getenv("GEMINI_MINUTE_REQUEST_LIMIT", "12"))
    with Session(engine()) as db, db.begin():
        # Lock the singleton before reading it, including in SQLite test databases.
        db.execute(
            update(GeminiUsage)
            .where(GeminiUsage.id == 1)
            .values(daily_count=GeminiUsage.daily_count)
        )
        usage = db.get_one(GeminiUsage, 1)
        instant = now()
        timestamp = instant.timestamp()
        recent = [item for item in usage.recent_requests if item > timestamp - 60]
        count = usage.daily_count if usage.day == instant.date() else 0
        if count >= daily_limit:
            raise GeminiLimitReached(
                "The daily Gemini limit was reached. Try again after midnight UTC."
            )
        if len(recent) >= minute_limit:
            raise GeminiLimitReached("The Gemini request limit was reached. Try again in a minute.")
        usage.day = instant.date()
        usage.daily_count = count + 1
        usage.recent_requests = [*recent, timestamp]
