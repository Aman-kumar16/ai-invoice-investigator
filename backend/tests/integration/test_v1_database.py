"""Exercise the V1 migration on PostgreSQL, separately from the V0.6 runtime."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, or_, select, text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from sqlalchemy.orm import Session as DbSession
from sqlalchemy.schema import CreateSchema, DropSchema

from invoice_investigator.db.v1.models import (
    Base,
    Email,
    GeminiUsage,
    GoodsReceipt,
    Investigation,
    Invoice,
    ProcessingJob,
    PurchaseOrder,
    PurchaseOrderLine,
    Supplier,
)
from invoice_investigator.db.v1.seed import TABLES, seed
from invoice_investigator.db.v1.states import (
    InvestigationStatus,
    JobType,
    PurchaseOrderStatus,
    ValidationStatus,
)

BACKEND = Path(__file__).parents[2]
FIXTURE = BACKEND.parent / "evals/datasets/development/seed/procurement.json"
INVOICE_TABLES = ("invoices", "invoice_lines", "investigations", "audit_events", "processing_jobs")
COUNTS = dict(zip((table.name for table in TABLES), (3, 10, 11, 11, 8), strict=True))


@pytest.fixture
def database():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to run the PostgreSQL V1 tests")
    schema = f"test_v1_{uuid4().hex}"
    engine = create_engine(
        url, hide_parameters=True, connect_args={"options": f"-csearch_path={schema}"}
    )
    try:
        with engine.begin() as connection:
            connection.execute(CreateSchema(schema))
        with engine.begin() as connection:
            config = Config(str(BACKEND / "alembic-v1.ini"))
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
        yield engine, schema
    finally:
        with engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True, if_exists=True))
        engine.dispose()


@pytest.fixture
def seeded(database):
    engine, schema = database
    with DbSession(engine) as db, db.begin():
        assert seed(db, FIXTURE) == COUNTS
    return engine, schema


def prepare_invoices(db):
    db.execute(text("INSERT INTO sessions (id, expires_at) VALUES ('s1', now()), ('s2', now())"))
    db.execute(
        text("""
        INSERT INTO invoices
            (id, session_id, invoice_number, supplier_name, po_number, file_name, file_path)
        VALUES ('inv1', 's1', 'DUP-1', 'Claimed supplier', 'PO-UNKNOWN', 'inv.pdf', 's1/inv.pdf'),
               ('inv2', 's2', 'DUP-1', NULL, NULL, 'inv.pdf', 's2/inv.pdf'),
               ('inv3', 's1', 'DUP-1', NULL, NULL, 'copy.pdf', 's1/copy.pdf')
    """)
    )
    db.execute(
        text("""
        INSERT INTO invoice_lines (id, invoice_id, po_line_reference, item_name)
        VALUES ('il1', 'inv1', 'missing', 'Claimed item'), ('il2', 'inv2', NULL, NULL)
    """)
    )
    db.execute(
        text("""
        INSERT INTO investigations (id, invoice_id) VALUES ('i1', 'inv1'), ('i2', 'inv2')
    """)
    )
    db.execute(
        text("""
        INSERT INTO audit_events (invoice_id, event_type)
        VALUES ('inv1', 'received'), ('inv2', 'received')
    """)
    )
    db.execute(text("INSERT INTO processing_jobs (invoice_id) VALUES ('inv1'), ('inv2')"))


def test_baseline_matches_models_and_is_empty(database):
    # Confirm the hand-reviewed migration matches ORM metadata and only initializes the usage budget.
    engine, _ = database
    with engine.begin() as connection:
        config = Config(str(BACKEND / "alembic-v1.ini"))
        config.attributes["connection"] = connection
        command.check(config)
        for table in Base.metadata.sorted_tables:
            count = connection.scalar(select(func.count()).select_from(table))
            assert count == int(table.name == "gemini_usage")
        command.downgrade(config, "base")
        command.upgrade(config, "head")
        assert connection.scalar(select(GeminiUsage.daily_count)) == 0


def test_additional_charges_upgrade_and_decimal_amount(database):
    # Upgrade existing invoices, then check an exact PostgreSQL numeric amount survives storage.
    engine, _ = database
    with engine.begin() as db:
        config = Config(str(BACKEND / "alembic-v1.ini"))
        config.attributes["connection"] = db
        command.downgrade(config, "v1_0001")
        prepare_invoices(db)
        command.upgrade(config, "head")
        assert db.scalars(select(Invoice.additional_charges)).all() == [[], [], []]
        db.execute(
            text(
                "UPDATE invoices SET additional_charges = CAST(:charges AS jsonb) WHERE id = 'inv1'"
            ),
            {"charges": '[{"description":"Freight","amount":75.00000001}]'},
        )
        amount = db.scalar(
            text("""
            SELECT CAST(additional_charges -> 0 ->> 'amount' AS numeric)
            FROM invoices WHERE id = 'inv1'
        """)
        )
        assert amount == Decimal("75.00000001")


def test_processing_job_type_upgrade_and_reuse(database):
    # Assign existing jobs the intake type and reuse an invoice's job for investigation.
    engine, _ = database
    with engine.begin() as db:
        config = Config(str(BACKEND / "alembic-v1.ini"))
        config.attributes["connection"] = db
        command.downgrade(config, "v1_0002")
        prepare_invoices(db)
        db.execute(text("UPDATE processing_jobs SET attempts = 2 WHERE invoice_id = 'inv1'"))
        command.upgrade(config, "head")

        job = select(ProcessingJob.job_type, ProcessingJob.attempts).where(
            ProcessingJob.invoice_id == "inv1"
        )
        job_type, attempts = db.execute(job).one()
        assert job_type is JobType.INVOICE_PROCESSING
        assert attempts == 2
        with pytest.raises(IntegrityError) as error, db.begin_nested():
            db.execute(
                text("""
                INSERT INTO processing_jobs (invoice_id, job_type) VALUES ('inv1', 'investigation')
            """)
            )
        assert error.value.orig.diag.constraint_name == "processing_jobs_pkey"
        db.execute(
            text("UPDATE processing_jobs SET job_type = 'investigation' WHERE invoice_id = 'inv1'")
        )
        assert db.execute(job).one()[0] is JobType.INVESTIGATION


def test_upgrade_workflow_failure_statuses(database):
    # Existing rows survive the upgrade, and PostgreSQL and the ORM both accept failed.
    engine, _ = database
    with engine.begin() as db:
        config = Config(str(BACKEND / "alembic-v1.ini"))
        config.attributes["connection"] = db
        command.downgrade(config, "v1_0003")
        prepare_invoices(db)
        db.execute(text("UPDATE invoices SET validation_status = 'matched' WHERE id = 'inv1'"))
        db.execute(text("UPDATE investigations SET status = 'completed' WHERE id = 'i1'"))
        command.upgrade(config, "head")

        validation = select(Invoice.validation_status).where(Invoice.id == "inv1")
        investigation = select(Investigation.status).where(Investigation.id == "i1")
        assert db.scalar(validation) is ValidationStatus.MATCHED
        assert db.scalar(investigation) is InvestigationStatus.COMPLETED
        db.execute(text("UPDATE invoices SET validation_status = 'failed' WHERE id = 'inv1'"))
        db.execute(text("UPDATE investigations SET status = 'failed' WHERE id = 'i1'"))
        assert db.scalar(validation) is ValidationStatus.FAILED
        assert db.scalar(investigation) is InvestigationStatus.FAILED


@pytest.mark.parametrize(
    "charges",
    [
        None,
        "null",
        "{}",
        "[1]",
        "[{}]",
        '[{"description":"Freight"}]',
        '[{"description":null,"amount":75}]',
        '[{"description":"Freight","amount":"75"}]',
    ],
)
def test_additional_charges_reject_invalid_entries(database, charges):
    # Reject missing arrays, non-object entries, and wrong types independently of the ORM.
    engine, _ = database
    with engine.begin() as db:
        prepare_invoices(db)
        with pytest.raises(IntegrityError), db.begin_nested():
            db.execute(
                text("UPDATE invoices SET additional_charges = CAST(:charges AS jsonb)"),
                {"charges": charges},
            )


def test_seed_idempotency_and_receipt_joins(seeded):
    # Rerun after commit, walk receipt ownership and allow a repeated item with a new line reference.
    engine, _ = seeded
    with DbSession(engine) as db, db.begin():
        assert seed(db, FIXTURE) == dict.fromkeys(COUNTS, 0)
        for table in TABLES:
            assert db.scalar(select(func.count()).select_from(table)) == COUNTS[table.name]
        order = db.scalar(select(PurchaseOrder).where(PurchaseOrder.po_number == "PO-010"))
        assert order.status is PurchaseOrderStatus.APPROVED
        assert len(order.lines) == 2
        line = next(line for line in order.lines if line.line_reference == "2")
        assert {rec.received_quantity for rec in line.receipts} == {Decimal(4)}
        assert (
            db.scalar(
                select(func.count()).select_from(
                    select(GoodsReceipt.id)
                    .join(GoodsReceipt.purchase_order_line)
                    .join(PurchaseOrderLine.purchase_order)
                    .join(PurchaseOrder.supplier)
                    .subquery()
                )
            )
            == COUNTS["goods_receipts"]
        )
        assert line.receipts[0].purchase_order_line.purchase_order.supplier.id == "SUP-001"
        assert any(len(line.receipts) > 1 for line in db.scalars(select(PurchaseOrderLine)))
        db.add(
            PurchaseOrderLine(
                purchase_order_id=order.id,
                line_reference="extra",
                item_name=line.item_name,
                quantity=Decimal("2.12345678"),
                unit_price=line.unit_price,
                unit_of_measure=line.unit_of_measure,
            )
        )
        db.flush()
        db.expire_all()
        repeated = [item for item in order.lines if item.item_name == line.item_name]
        assert {item.line_reference for item in repeated} == {"1", "2", "extra"}
        assert next(item for item in repeated if item.line_reference == "extra").quantity == (
            Decimal("2.12345678")
        )


def test_email_threads_and_cross_thread_reference(seeded):
    # Follow the purchase order to its thread, then a reference to a separate unlinked thread.
    engine, _ = seeded
    with DbSession(engine) as db:
        thread_id = db.scalar(
            select(Email.thread_id)
            .join(
                PurchaseOrder,
                (Email.purchase_order_id == PurchaseOrder.id)
                & (Email.supplier_id == PurchaseOrder.supplier_id),
            )
            .where(PurchaseOrder.po_number == "PO-004")
        )
        messages = db.scalars(
            select(Email).where(Email.thread_id == thread_id).order_by(Email.sent_at)
        ).all()
        assert [message.id for message in messages] == ["MSG-401"]
        assert "Q-784" in messages[0].body
        following = db.scalars(
            select(Email)
            .where(
                Email.supplier_id == messages[0].supplier_id,
                Email.thread_id != thread_id,
                or_(Email.subject.contains("Q-784"), Email.body.contains("Q-784")),
            )
            .order_by(Email.sent_at)
        ).all()
        assert [message.id for message in following] == ["MSG-402", "MSG-403"]
        assert all(message.purchase_order_id is None for message in following)
        assert following[1].sent_at.utcoffset().total_seconds() == 0


def test_concurrent_seeds(database):
    # Concurrent requests must load the corpus once and agree on the committed rows.
    engine, _ = database
    ready = Barrier(2, timeout=10)

    def run_seed():
        with DbSession(engine) as db, db.begin():
            ready.wait()
            return seed(db, FIXTURE)

    with ThreadPoolExecutor(max_workers=2) as pool:
        imports = [pool.submit(run_seed) for _ in range(2)]
        counts = [result.result(timeout=30) for result in imports]
    assert COUNTS in counts
    assert dict.fromkeys(COUNTS, 0) in counts


@pytest.mark.parametrize(
    "problem", ("different email", "extra receipt", "precision", "foreign key")
)
def test_seed_refuses_conflicts_and_rolls_back(database, tmp_path, problem):
    # Reject conflicting existing rows and roll back partial inserts if a database constraint fails.
    engine, _ = database
    data = json.loads(FIXTURE.read_bytes())
    amended = tmp_path / "procurement.json"
    if problem in {"different email", "extra receipt"}:
        with DbSession(engine) as db, db.begin():
            seed(db, FIXTURE)
            db.execute(text("DELETE FROM emails WHERE id = 'MSG-902'"))
    if problem == "extra receipt":
        data["goods_receipts"].pop()
    if problem == "different email":
        data["emails"][0]["body"] = "Conflicting text"
    if problem == "precision":
        data["purchase_order_lines"][-1]["unit_price"] = "5.500000001"
    if problem == "foreign key":
        data["emails"][-1]["supplier_id"] = "unknown"
    amended.write_text(json.dumps(data), encoding="utf-8")
    expected = IntegrityError if problem == "foreign key" else ValueError
    with pytest.raises(expected), DbSession(engine) as db, db.begin():
        seed(db, amended)
    with DbSession(engine) as db:
        existing = problem in {"different email", "extra receipt"}
        assert db.scalar(select(func.count()).select_from(Supplier)) == (3 if existing else 0)
        assert db.scalar(select(func.count()).select_from(Email)) == (7 if existing else 0)
        assert db.get(Email, "MSG-902") is None


@pytest.mark.parametrize(
    ("statement", "constraint"),
    [
        (
            "UPDATE purchase_orders SET status = 'draft' WHERE id = 'po-001'",
            "ck_purchase_orders_status",
        ),
        (
            "UPDATE invoices SET validation_status = 'wrong' WHERE id = 'inv1'",
            "ck_invoices_validation_status",
        ),
        (
            "UPDATE invoices SET approval_status = 'wrong' WHERE id = 'inv1'",
            "ck_invoices_approval_status",
        ),
        ("UPDATE investigations SET status = 'wrong' WHERE id = 'i1'", "ck_investigations_status"),
        (
            "UPDATE processing_jobs SET status = 'wrong' WHERE invoice_id = 'inv1'",
            "ck_processing_jobs_status",
        ),
        (
            "UPDATE processing_jobs SET job_type = 'wrong' WHERE invoice_id = 'inv1'",
            "ck_processing_jobs_job_type",
        ),
        (
            "UPDATE purchase_orders SET po_number = 'PO-002' WHERE id = 'po-001'",
            "purchase_orders_po_number_key",
        ),
        (
            "UPDATE suppliers SET vat_id = 'DE000000002' WHERE id = 'SUP-001'",
            "suppliers_vat_id_key",
        ),
        (
            "UPDATE purchase_orders SET supplier_id = 'missing' WHERE id = 'po-002'",
            "purchase_orders_supplier_id_fkey",
        ),
        (
            "UPDATE purchase_order_lines SET line_reference = '1' WHERE id = 'pol-010-b'",
            "uq_po_lines_order_reference",
        ),
        (
            "INSERT INTO purchase_order_lines VALUES ('new', 'missing', '1', 'item', 1, 1, 'C62')",
            "purchase_order_lines_purchase_order_id_fkey",
        ),
        (
            "UPDATE purchase_order_lines SET purchase_order_id = 'po-002' WHERE id = 'pol-001'",
            "ck_purchase_order_line_owner",
        ),
        (
            "UPDATE goods_receipts SET purchase_order_line_id = 'missing'",
            "goods_receipts_purchase_order_line_id_fkey",
        ),
        (
            "UPDATE invoices SET session_id = 'missing' WHERE id = 'inv1'",
            "invoices_session_id_fkey",
        ),
        (
            "UPDATE invoices SET supplier_id = 'missing' WHERE id = 'inv1'",
            "invoices_supplier_id_fkey",
        ),
        (
            "UPDATE invoices SET purchase_order_id = 'po-001' WHERE id = 'inv1'",
            "ck_invoices_po_requires_supplier",
        ),
        (
            "UPDATE invoices SET purchase_order_id = 'po-003', supplier_id = 'SUP-001' WHERE id = 'inv1'",
            "fk_invoices_po_supplier",
        ),
        (
            "UPDATE emails SET purchase_order_id = 'po-003' WHERE id = 'MSG-401'",
            "fk_emails_po_supplier",
        ),
        (
            "UPDATE emails SET supplier_id = 'missing' WHERE id = 'MSG-402'",
            "emails_supplier_id_fkey",
        ),
        (
            "UPDATE invoice_lines SET invoice_id = 'missing' WHERE id = 'il1'",
            "invoice_lines_invoice_id_fkey",
        ),
        (
            "UPDATE invoice_lines SET purchase_order_line_id = 'pol-001' WHERE id = 'il1'",
            "ck_invoice_line_order",
        ),
        ("UPDATE audit_events SET invoice_id = 'missing'", "audit_events_invoice_id_fkey"),
        (
            "UPDATE investigations SET invoice_id = 'missing' WHERE id = 'i1'",
            "investigations_invoice_id_fkey",
        ),
        (
            "INSERT INTO investigations (id, invoice_id) VALUES ('other', 'inv1')",
            "investigations_invoice_id_key",
        ),
        (
            "INSERT INTO processing_jobs (invoice_id) VALUES ('missing')",
            "processing_jobs_invoice_id_fkey",
        ),
        ("INSERT INTO processing_jobs (invoice_id) VALUES ('inv1')", "processing_jobs_pkey"),
    ],
)
def test_database_constraints(seeded, statement, constraint):
    # Use direct SQL so failures prove PostgreSQL enforces the rule independently of the ORM.
    engine, _ = seeded
    with engine.begin() as db:
        prepare_invoices(db)
        with pytest.raises(IntegrityError) as error, db.begin_nested():
            db.execute(text(statement))
        assert error.value.orig.diag.constraint_name == constraint


def test_verified_and_unmatched_invoice_relationships(seeded):
    # Claims survive absent links, and valid links prevent reassignment to a different order.
    engine, _ = seeded
    with engine.begin() as db:
        prepare_invoices(db)
        unmatched = db.execute(
            select(
                Invoice.supplier_name,
                Invoice.po_number,
                Invoice.supplier_id,
                Invoice.purchase_order_id,
            ).where(Invoice.id == "inv1")
        ).one()
        assert unmatched == ("Claimed supplier", "PO-UNKNOWN", None, None)
        assert db.execute(
            text("""
            SELECT po_line_reference, purchase_order_line_id FROM invoice_lines WHERE id = 'il1'
        """)
        ).one() == ("missing", None)
        db.execute(
            text("""
            UPDATE invoices SET supplier_id = 'SUP-001', purchase_order_id = 'po-001' WHERE id = 'inv1'
        """)
        )
        with pytest.raises(IntegrityError, match="verified invoice order"), db.begin_nested():
            db.execute(
                text("""
                UPDATE invoice_lines SET purchase_order_line_id = 'pol-002' WHERE id = 'il1'
            """)
            )
        db.execute(
            text("""
            UPDATE invoice_lines SET purchase_order_line_id = 'pol-001' WHERE id = 'il1'
        """)
        )
        with pytest.raises(IntegrityError, match="Clear verified lines"), db.begin_nested():
            db.execute(text("UPDATE invoices SET purchase_order_id = NULL WHERE id = 'inv1'"))
        db.execute(text("DELETE FROM sessions WHERE id = 's1'"))
        for table in INVOICE_TABLES:
            assert db.scalar(text(f"SELECT count(*) FROM {table}")) == 1


def test_session_isolation_with_an_unprivileged_role(seeded):
    # Check session scoping for reads, updates and inserts with a real non-owner role.
    engine, schema = seeded
    role = f"test_app_{uuid4().hex}"
    with engine.connect() as db:
        prepare_invoices(db)
        db.execute(text(f"CREATE ROLE {role} NOLOGIN"))
        db.execute(text(f"GRANT USAGE ON SCHEMA {schema} TO {role}"))
        db.execute(text(f"GRANT SELECT ON ALL TABLES IN SCHEMA {schema} TO {role}"))
        for table in INVOICE_TABLES:
            db.execute(text(f"GRANT INSERT, UPDATE, DELETE ON {table} TO {role}"))
        db.execute(text(f"SET LOCAL ROLE {role}"))
        for table in INVOICE_TABLES:
            assert db.scalar(text(f"SELECT count(*) FROM {table}")) == 0
        db.execute(text("SET LOCAL invoice_investigator.session_id = 's1'"))
        assert db.scalar(text("SELECT count(*) FROM invoices")) == 2
        db.execute(
            text("""
            UPDATE invoices SET supplier_id = 'SUP-001', purchase_order_id = 'po-001' WHERE id = 'inv1'
        """)
        )
        db.execute(
            text("""
            UPDATE invoice_lines SET purchase_order_line_id = 'pol-001' WHERE id = 'il1'
        """)
        )
        for table in INVOICE_TABLES[1:]:
            assert db.scalars(text(f"SELECT invoice_id FROM {table}")).all() == ["inv1"]
            assert db.execute(text(f"DELETE FROM {table} WHERE invoice_id = 'inv2'")).rowcount == 0
        with pytest.raises(ProgrammingError, match="row-level security"), db.begin_nested():
            db.execute(text("INSERT INTO invoice_lines (id, invoice_id) VALUES ('leak', 'inv2')"))
        with pytest.raises(ProgrammingError, match="permission denied"), db.begin_nested():
            db.execute(text("UPDATE emails SET body = 'changed'"))
        db.execute(text("SET LOCAL invoice_investigator.session_id = 's2'"))
        assert db.scalars(text("SELECT id FROM invoices")).all() == ["inv2"]
        for table in INVOICE_TABLES[1:]:
            assert db.scalars(text(f"SELECT invoice_id FROM {table}")).all() == ["inv2"]
        assert db.scalar(text("SELECT count(*) FROM emails")) == COUNTS["emails"]
