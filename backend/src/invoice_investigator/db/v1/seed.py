"""Explicitly load the synthetic V1 procurement and correspondence dataset."""

import argparse
import json
import os
import re
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

from sqlalchemy import Table, create_engine, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .models import Base, Email, GoodsReceipt, PurchaseOrder, PurchaseOrderLine, Supplier

TABLES = tuple(
    Base.metadata.tables[model.__tablename__]
    for model in (Supplier, PurchaseOrder, PurchaseOrderLine, GoodsReceipt, Email)
)
DECIMAL_VALUE = re.compile(r"[0-9]{1,15}(?:[.][0-9]{1,8})?")


class SeedConflict(ValueError):
    """A stored business row differs from the intended corpus."""


def fixture_records(table: Table, rows: list[dict]) -> dict[str, dict]:
    """Parse fixture values into the types returned by PostgreSQL."""
    if not isinstance(rows, list):
        raise TypeError(f"Expected a list in {table.name}")
    records = {}
    for entry in rows:
        if not isinstance(entry, dict) or set(entry) != set(table.columns.keys()):
            raise ValueError(f"Unexpected fields in {table.name}")
        row = dict(entry)
        for column in table.columns:
            name, value = column.name, row[column.name]
            field = f"{table.name}.{name}"
            if value is None and column.nullable:
                continue
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Expected a nonempty string for {field}")
            value_type = column.type.python_type
            if value_type is Decimal:
                if not DECIMAL_VALUE.fullmatch(value):
                    raise ValueError(f"Invalid decimal in {field}")
                row[name] = Decimal(value)
            elif value_type is date:
                row[name] = date.fromisoformat(value)
            elif value_type is datetime:
                timestamp = datetime.fromisoformat(value)
                if timestamp.utcoffset() is None:
                    raise ValueError(f"Expected a timezone offset for {field}")
                row[name] = timestamp.astimezone(UTC)
        if row["id"] in records:
            raise ValueError(f"Duplicate ID in {table.name}")
        records[row["id"]] = row
    return records


def seed(db: Session, path: Path) -> dict[str, int]:
    """Insert missing fixture rows. Run once per read-committed transaction."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or set(data) != {table.name for table in TABLES}:
        raise ValueError("Expected exactly the five V1 seed tables")
    pending = {table: fixture_records(table, data[table.name]) for table in TABLES}

    # Serialize imports and block concurrent writes while comparing the corpus.
    table_names = ", ".join(table.name for table in TABLES)
    db.execute(text(f"LOCK TABLE {table_names} IN SHARE ROW EXCLUSIVE MODE"))
    for table, rows in pending.items():
        for existing in db.execute(select(table)).mappings():
            if rows.pop(existing["id"], None) != dict(existing):
                raise SeedConflict(f"Conflicting or extra row in {table.name}")

    for table, rows in pending.items():
        if rows:
            db.execute(table.insert(), list(rows.values()))
    return {table.name: len(rows) for table, rows in pending.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--disposable",
        action="store_true",
        required=True,
        help="Confirm DATABASE_URL points to the intended development PostgreSQL database.",
    )
    parser.add_argument("fixture", type=Path)
    args = parser.parse_args()
    url = os.getenv("DATABASE_URL")
    if not url:
        parser.error("Set DATABASE_URL to the migrated development database.")
    try:
        engine = create_engine(url, hide_parameters=True, isolation_level="READ COMMITTED")
        if engine.dialect.name != "postgresql":
            parser.error("The V1 seed requires PostgreSQL.")
        with Session(engine) as db, db.begin():
            inserted = seed(db, args.fixture)
    except SeedConflict as error:
        parser.exit(1, f"V1 seed failed. {error}. No rows were committed.\n")
    except (OSError, TypeError, ValueError, SQLAlchemyError) as error:
        parser.exit(1, f"V1 seed failed ({type(error).__name__}). No rows were committed.\n")
    for table, count in inserted.items():
        print(f"{table}: {count} inserted")


if __name__ == "__main__":
    main()
