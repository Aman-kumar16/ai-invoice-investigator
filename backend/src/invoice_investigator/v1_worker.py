"""Run V1 invoice-processing jobs without holding a transaction during external calls."""

import logging
import time
from collections.abc import Callable

from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError

from .db.session import engine
from .db.v1.models import ProcessingJob
from .db.v1.states import JobType
from .extraction.errors import ExtractionDeferred, ExtractionError, TransientExtractionError
from .extraction.pdf import extract_v1
from .infrastructure.storage import read_pdf as storage_read
from .investigation.result import Result
from .investigation.v1_agent import investigate
from .invoices.schemas import InvoiceData
from .jobs import queue

log = logging.getLogger(__name__)


def process_one(
    *,
    read_pdf: Callable[[str], bytes] = storage_read,
    extract: Callable[[bytes], InvoiceData] = extract_v1,
    run_investigation: Callable[[str], Result] = investigate,
) -> bool:
    work = queue.claim()
    if work is None:
        return False
    try:
        if work.job_type == JobType.INVESTIGATION:
            investigation = run_investigation(work.invoice_id)
            result = None
        else:
            investigation = None
            result = extract(read_pdf(work.file_path))
    except ExtractionDeferred as exc:
        queue.finish(work, deferred=True, retry_at=exc.retry_at)
    except TransientExtractionError as exc:
        queue.finish(work, error=str(exc), transient=True, retry_at=exc.retry_at)
    except ExtractionError as exc:
        queue.finish(work, error=str(exc))
    else:
        queue.finish(work, extraction=result, investigation=investigation)
    return True


def run() -> None:
    try:
        with engine().begin() as connection:
            connection.execute(text("SET LOCAL row_security = off"))
            connection.execute(select(ProcessingJob.invoice_id).limit(0))
    except SQLAlchemyError:
        log.error("V1 worker cannot access the processing queue.")
        raise SystemExit(1) from None
    while True:
        try:
            if not process_one():
                time.sleep(1)
        except SQLAlchemyError:
            log.error("V1 worker database operation failed.")
            time.sleep(5)


if __name__ == "__main__":
    run()
