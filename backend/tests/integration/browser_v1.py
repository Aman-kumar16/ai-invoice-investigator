"""Serve a seeded V1 for browser tests with local PDF and Gemini fixtures."""

import json
import os
from contextlib import contextmanager
from threading import Event, Thread
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import uvicorn
from alembic import command
from alembic.config import Config
from google.genai import types
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema, DropSchema

from invoice_investigator.db.session import engine
from invoice_investigator.db.v1.seed import seed
from invoice_investigator.infrastructure import gemini, storage
from invoice_investigator.v1_main import app
from invoice_investigator.v1_worker import process_one

from .test_v1_database import BACKEND, FIXTURE
from .test_v1_invoices import ROOT, SCENARIOS, claims
from .test_v1_review import tool_call


def model_reply(*, contents, **request):
    if not isinstance(contents, str):
        if len(contents) == 1 and "PO-004" in contents[0].parts[0].text:
            return tool_call("search_emails", term="Q-784")
        return types.GenerateContentResponse()

    facts = json.loads(contents[contents.index("{") :])
    sources = {item["ref"]: item["excerpt"] for item in facts["evidence"]}
    quotation = "I approve EUR 850 per unit for quotation Q-784"
    findings = []
    for discrepancy in facts["invoice"]["discrepancies"]:
        if discrepancy["check"] == "unit_price" and quotation in sources.get("email:MSG-403", ""):
            findings.append(
                {
                    "discrepancy_id": discrepancy["discrepancy_id"],
                    "explanation": "A later quotation records the revised unit price.",
                    "citations": [{"ref": "email:MSG-403", "quote": quotation}],
                    "action": "Review the quotation with procurement.",
                    "reasoning": "The original order and the revised quote show different prices.",
                    "limitations": ["The available correspondence does not amend the order."],
                    "contradictions": ["The purchase order still lists the original unit price."],
                    "unresolved_questions": ["Has procurement confirmed the change?"],
                }
            )
    return SimpleNamespace(text=json.dumps({"findings": findings}))


@contextmanager
def provider(*args):
    yield SimpleNamespace(models=SimpleNamespace(generate_content=model_reply))


def main():
    schema = f"browser_v1_{uuid4().hex}"
    test_url = make_url(os.environ["TEST_DATABASE_URL"])
    url = test_url.update_query_dict({"options": f"-csearch_path={schema}"})
    os.environ.update(
        DATABASE_URL=url.render_as_string(hide_password=False),
        INVOICE_CATALOGUE=str(ROOT / "sample_catalogue.json"),
        SECURE_COOKIES="false",
        GEMINI_API_KEY="browser-fixture",
        GEMINI_INVESTIGATION_MAX_CALLS="3",
        GEMINI_DAILY_REQUEST_LIMIT="500",
        GEMINI_MINUTE_REQUEST_LIMIT="120",
    )
    pdfs = {
        f"samples/{path.name}": path.read_bytes()
        for path in (ROOT / "inputs" / "pdf").glob("*.pdf")
    }
    extraction = {pdfs[f"samples/{case[1]}.pdf"]: claims(case) for case in SCENARIOS}
    stop = Event()

    def run_worker():
        while not stop.is_set():
            if not process_one(read_pdf=pdfs.__getitem__, extract=extraction.__getitem__):
                stop.wait(0.1)

    admin = create_engine(test_url, hide_parameters=True)
    with admin.begin() as connection:
        connection.execute(CreateSchema(schema))
    try:
        with engine().begin() as connection:
            config = Config(str(BACKEND / "alembic-v1.ini"))
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
        with Session(engine()) as db, db.begin():
            seed(db, FIXTURE)
        with (
            patch.object(storage, "read_pdf", pdfs.__getitem__),
            patch.object(gemini, "client", provider),
        ):
            worker = Thread(target=run_worker, daemon=True)
            worker.start()
            try:
                uvicorn.run(app, host="127.0.0.1", port=8017)
            finally:
                stop.set()
                worker.join()
    finally:
        engine().dispose()
        with admin.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))
        admin.dispose()


if __name__ == "__main__":
    main()
