"""Load synthetic procurement records into a migrated development database."""

import argparse
import json
import os
import re
from datetime import date
from decimal import Decimal
from pathlib import Path

from sqlalchemy import Table, create_engine, select
from sqlalchemy.orm import Session

from .models import OrderLine, PurchaseOrder, Receipt, Supplier
from .session import Base

TABLES = tuple(
    Base.metadata.tables[model.__tablename__]
    for model in (Supplier, PurchaseOrder, OrderLine, Receipt)
)


def _records(table: Table, rows: list[dict]) -> dict[tuple, dict]:
    """Convert dates and decimals before comparing existing rows with the file."""
    records = {}
    for row in rows:
        if set(row) != set(table.columns.keys()):
            raise ValueError(f"Unexpected fields in {table.name}")
        for column in table.columns:
            name = column.name
            value = row[name]
            if value is None and column.nullable:
                continue
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"Expected a string for {table.name}.{name}")
            if column.type.python_type is date:
                row[name] = date.fromisoformat(value)
            elif column.type.python_type is Decimal:
                if not re.fullmatch(r"[0-9]{1,15}(?:[.][0-9]{1,8})?", value):
                    raise ValueError(f"Invalid decimal in {table.name}.{name}")
                row[name] = Decimal(value)
        key = tuple(row[c.name] for c in table.primary_key)
        if key in records:
            raise ValueError(f"Duplicate key in {table.name}")
        records[key] = row
    return records


def seed(db: Session, path: Path) -> None:
    """Insert missing fixture rows. The caller owns the transaction."""
    data = json.loads(path.read_text(encoding="utf-8"))
    if set(data) != {table.name for table in TABLES}:
        raise ValueError("Expected exactly the four procurement tables")

    # Even one extra receipt changes the available quantity. Check every table
    # before inserting anything so a conflict leaves existing records alone.
    pending = {}
    for table in TABLES:
        rows = _records(table, data[table.name])
        for record in db.execute(select(table)).mappings():
            key = tuple(record[c.name] for c in table.primary_key)
            if rows.pop(key, None) != dict(record):
                raise ValueError(f"Conflicting or extra row in {table.name}")
        if rows:
            pending[table] = list(rows.values())
    for table, missing in pending.items():
        db.execute(table.insert(), missing)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--disposable",
        action="store_true",
        required=True,
        help="Confirm TEST_DATABASE_URL points to a disposable development database.",
    )
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        parser.error("Set TEST_DATABASE_URL to the migrated disposable database.")
    with Session(create_engine(url, hide_parameters=True)) as db, db.begin():
        seed(db, args.path)


if __name__ == "__main__":
    main()
