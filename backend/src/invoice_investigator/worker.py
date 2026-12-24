"""Run intake, investigation and expired-session cleanup."""

import logging
import time

from sqlalchemy import delete
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .db.models import DemoSession
from .db.session import engine, now
from .jobs import intake
from .jobs import investigation as investigation_jobs

log = logging.getLogger(__name__)


def cleanup() -> None:
    with Session(engine()) as db, db.begin():
        investigation_jobs.expire_stalled(db)
        db.execute(delete(DemoSession).where(DemoSession.expires_at <= now()))


def run() -> None:
    metrics = logging.getLogger("invoice_investigator.investigation.agent")
    metrics.setLevel(logging.INFO)
    metrics.addHandler(logging.StreamHandler())
    metrics.propagate = False
    next_cleanup = 0.0
    while True:
        try:
            if time.monotonic() >= next_cleanup:
                cleanup()
                next_cleanup = time.monotonic() + 30
            processed = intake.process_one()
            if not investigation_jobs.process_one() and not processed:
                time.sleep(1)
        except SQLAlchemyError:
            log.error("Database operation failed. Retrying shortly.")
            time.sleep(5)


if __name__ == "__main__":
    run()
