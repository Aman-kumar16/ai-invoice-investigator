"""Opt-in development evaluation. Run in an isolated process with synthetic inputs."""

import argparse
import json
import os
import time
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from google.genai import models, types
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from invoice_investigator.db.demo_seed import seed
from invoice_investigator.db.models import DemoSession
from invoice_investigator.db.session import Base, now
from invoice_investigator.extraction import TransientExtractionError, extract
from invoice_investigator.infrastructure import gemini
from invoice_investigator.investigation import agent
from invoice_investigator.investigation.evidence import snapshot
from invoice_investigator.investigation.search import DOCUMENT_CLASSIFICATION, resolve_documents
from invoice_investigator.invoices.intake import enqueue
from invoice_investigator.invoices.processing import save_result


def emit(**values):
    print(json.dumps(values), flush=True)


def differences(expected, actual):
    """Report field names only. Equivalent decimal spellings count as equal."""
    errors = []
    for key, value in expected.items():
        found = actual.get(key)
        if isinstance(value, list):
            if not isinstance(found, list) or len(value) != len(found):
                errors.append(key)
                continue
            for index, (left, right) in enumerate(zip(value, found, strict=True)):
                errors.extend(f"{key}.{index}.{field}" for field in differences(left, right))
        elif (
            key
            in {
                "quantity",
                "unit_price",
                "net_amount",
                "amount",
                "net_total",
                "gross_total",
                "vat_rate",
                "vat_total",
            }
            and value
            and found
        ):
            if Decimal(value) != Decimal(found):
                errors.append(key)
        elif value != found:
            errors.append(key)
    return errors


def single_call(facts, evidence):
    # Give the classifier all relevant price evidence in one request.
    catalog = evidence.get("catalog")
    records = {"order": evidence["order"]}
    if catalog:
        records["documents"] = catalog
    else:
        records["correspondence"] = evidence["correspondence"]
    payload = {key: [c.model_dump() for c in group] for key, group in records.items()}
    with gemini.client(os.environ["GEMINI_API_KEY"], 25000) as client:
        response = client.models.generate_content(
            model=gemini.model_name(),
            contents=json.dumps({"facts": facts, "records": payload}),
            config=types.GenerateContentConfig(
                system_instruction=agent._SAFETY
                + "\n"
                + (DOCUMENT_CLASSIFICATION if catalog else agent._CLASSIFY),
                response_mime_type="application/json",
                response_json_schema=agent._Decision.model_json_schema(),
                max_output_tokens=1536,
            ),
        )
    decision = agent._Decision.model_validate_json(response.text or "")
    if "documents" in records:
        return resolve_documents(facts, records["order"], records["documents"], decision)
    return agent._resolve(facts, records, decision)


def compare_advice(case_id, expected, facts, evidence, *, compare_single=False):
    # A rules-only price hold requests clarification regardless of the email.
    methods = [
        ("rules", None),
        ("investigator", agent.investigate),
    ]
    if compare_single:
        methods.append(("single", single_call))
    for name, method in methods:
        try:
            if method is None:
                action = "clarify"
                ids = {facts["po_number"]}
            else:
                result = method(facts, evidence)
                ids = {c.id for c in result.citations}
                action = (
                    "clarify"
                    if result.uncertain
                    else "procurement"
                    if "procurement" in result.recommendation
                    else "supplier"
                    if "supplier" in result.recommendation
                    else "other"
                )
            target = {
                "escalate to Procurement for authorized PO amendment": "procurement",
                "request supplier correction": "supplier",
                "request supplier correction to EUR 100 per unit; retain hold until corrected invoice is received and revalidated": "supplier",
                "request clarification; hold invoice": "clarify",
            }[expected["recommendation"]]
            emit(
                trace=result.tool_trace if method else [],
                case=case_id,
                method=name,
                action=action,
                citation_ids=sorted(ids),
                correct=action == target,
                supported=set(expected["evidence_ids"]) <= ids
                and ids.isdisjoint(expected.get("must_not_cite", [])),
            )
        except Exception as exc:  # noqa: BLE001 - record the failed case without provider data
            emit(case=case_id, method=name, error=type(exc).__name__)


def extract_for_evaluation(content, filename):
    try:
        return extract(content, filename)
    except TransientExtractionError:
        # A temporary outage should not block every scenario that shares this invoice.
        # The request wrapper paces and counts the retry against the same budget.
        emit(file=filename, retry=True)
        return extract(content, filename)


def evaluate(root, *, compare_single=False, selected_cases=None):
    cases = json.loads((root / "expected/cases.json").read_bytes())
    if selected_cases is not None:
        unknown = selected_cases - {case["id"] for case in cases}
        if unknown:
            raise SystemExit("Unknown case IDs: " + ", ".join(sorted(unknown)))
    os.environ["SAMPLE_DIR"] = str(root / "inputs")
    targets = json.loads((root / "expected/normalized.json").read_bytes())
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    legacy_seed = root / "seed/procurement-v0.6.json"
    with Session(engine) as db, db.begin():
        seed(db, legacy_seed if legacy_seed.is_file() else root / "seed/procurement.json")
    cache = {}
    for case in cases:
        key = case["id"]
        if selected_cases and key not in selected_cases:
            continue
        with Session(engine) as db, db.begin():
            db.add(DemoSession(id=key, expires_at=now()))
            for index, step in enumerate(case["steps"]):
                path = root / step.get("upload", "inputs/invoice.pdf")
                content = path.read_bytes()
                if path not in cache:
                    try:
                        data = extract_for_evaluation(content, path.name)
                        cache[path] = data
                        emit(
                            file=path.name,
                            differences=differences(targets[path.name], data.model_dump()),
                        )
                    except Exception as exc:  # noqa: BLE001 - record the failed case without provider data
                        cache[path] = None
                        emit(file=path.name, error=type(exc).__name__)
                if cache[path] is None:
                    emit(case=key, step=index, blocked=True)
                    break
                row = enqueue(db, key, path.name, content, step.get("sample_case_id"))
                save_result(db, row, cache[path])
                row.job.status = "completed"
                db.flush()
                issues = sorted(i["kind"] for i in row.matching["issues"])
                correct = (
                    row.validation_status in ("review", "hold")
                    if step.get("expected_not_matched")
                    else row.validation_status == step["expected_validation_status"]
                    and issues == sorted(step["expected_issues"])
                )
                emit(
                    case=key,
                    step=index,
                    match=correct,
                    supplier=row.supplier_id == step["expected_supplier_id"],
                    order=row.po_number == step["expected_po_number"],
                    issues=issues,
                )
                if "expected_investigation" in step and issues == ["price_mismatch"]:
                    compare_advice(
                        key,
                        step["expected_investigation"],
                        *snapshot(db, row),
                        compare_single=compare_single,
                    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--max-requests", type=int, required=True, choices=range(1, 61))
    parser.add_argument(
        "--compare-single", action="store_true", help="Include the single-call evaluation baseline."
    )
    parser.add_argument("--cases", help="Comma-separated case IDs to run.")
    args = parser.parse_args()
    if not os.getenv("GEMINI_API_KEY"):
        parser.error("Configure Gemini before running the live comparison.")
    original = models.Models.generate_content
    count = 0
    next_request = 0.0

    def measured(client, **kwargs):
        nonlocal count, next_request
        if count >= args.max_requests:
            raise RuntimeError("Request budget reached")
        # Space calls to avoid a burst when the same model serves both tasks.
        time.sleep(max(0.0, next_request - time.monotonic()))
        next_request = time.monotonic() + 8
        count += 1
        started = time.monotonic()
        tokens = None
        try:
            result = original(client, **kwargs)
            if result.usage_metadata:
                tokens = result.usage_metadata.total_token_count
            return result
        except agent.errors.APIError as exc:
            emit(provider_status=exc.code)
            raise
        finally:
            emit(request=count, seconds=round(time.monotonic() - started, 2), tokens=tokens)

    emit(model=gemini.model_name(), limit=args.max_requests)
    # The isolated evaluator enforces its own budget independently of the deployed worker.
    with (
        patch.object(models.Models, "generate_content", measured),
        patch.object(gemini, "reserve_request"),
    ):
        evaluate(
            args.dataset.resolve(),
            compare_single=args.compare_single,
            selected_cases={case.strip() for case in args.cases.split(",")} if args.cases else None,
        )


if __name__ == "__main__":
    main()
