"""Reserve Gemini calls across all workers before sending requests."""

import os
from datetime import UTC, datetime, time, timedelta
from typing import cast

from sqlalchemy import update
from sqlalchemy.orm import Session

from ..db.models import GeminiUsage
from ..db.session import engine, now
from ..db.v1.models import GeminiUsage as V1GeminiUsage


class GeminiLimitReached(Exception):
    """A safe message for work that was blocked before calling Gemini."""


class GeminiMinuteLimit(GeminiLimitReached):
    def __init__(self, retry_at: datetime):
        super().__init__("The Gemini request limit was reached. Try again in a minute.")
        self.retry_at = retry_at


class GeminiDailyLimit(GeminiLimitReached):
    def __init__(self, retry_at: datetime):
        super().__init__("The daily Gemini request limit was reached.")
        self.retry_at = retry_at


def reserve_request(*, v1: bool = False) -> None:
    daily_limit = int(os.getenv("GEMINI_DAILY_REQUEST_LIMIT", "200"))
    minute_limit = int(os.getenv("GEMINI_MINUTE_REQUEST_LIMIT", "12"))
    model: type[V1GeminiUsage | GeminiUsage] = V1GeminiUsage if v1 else GeminiUsage
    with Session(engine()) as db, db.begin():
        # Lock the singleton before reading it, including in SQLite test databases.
        db.execute(update(model).where(model.id == 1).values(daily_count=model.daily_count))
        usage = cast(V1GeminiUsage | GeminiUsage, db.get_one(model, 1))
        instant = now()
        timestamp = instant.timestamp()
        recent = [item for item in usage.recent_requests if item > timestamp - 60]
        count = usage.daily_count if usage.day == instant.date() else 0
        if v1 and (daily_limit <= 0 or minute_limit <= 0):
            raise GeminiLimitReached("Gemini requests are disabled.")
        if count >= daily_limit:
            if v1:
                raise GeminiDailyLimit(
                    datetime.combine(instant.date() + timedelta(days=1), time(), UTC)
                )
            raise GeminiLimitReached(
                "The daily Gemini limit was reached. Try again after midnight UTC."
            )
        if minute_limit <= 0:
            raise GeminiLimitReached("Gemini requests are disabled.")
        if len(recent) >= minute_limit:
            oldest_needed = sorted(recent)[-minute_limit]
            raise GeminiMinuteLimit(datetime.fromtimestamp(oldest_needed + 60, UTC))
        usage.day = instant.date()
        usage.daily_count = count + 1
        usage.recent_requests = [*recent, timestamp]
