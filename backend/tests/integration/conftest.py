import os
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema, DropSchema

from invoice_investigator.db.session import engine
from invoice_investigator.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    # An explicit Postgres test URL opts in to testing each case in a private schema.
    database = os.getenv("TEST_DATABASE_URL")
    schema = "test_" + uuid4().hex
    if database:
        url = make_url(database).update_query_dict({"options": f"-csearch_path={schema}"})
        monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    else:
        monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path.as_posix()}/intake.sqlite")
    monkeypatch.setenv("SECURE_COOKIES", "false")
    engine.cache_clear()
    if database:
        with engine().begin() as connection:
            connection.execute(CreateSchema(schema))
        engine().dispose()
    else:

        @event.listens_for(engine(), "connect")
        def enforce_cascades(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")

    try:
        # Exercise the actual migration for every case.
        command.upgrade(Config(str(Path(__file__).parents[2] / "alembic.ini")), "head")
        with TestClient(app) as visitor:
            yield visitor
    finally:
        if database:
            with engine().begin() as connection:
                connection.execute(DropSchema(schema, cascade=True))
        engine().dispose()
        engine.cache_clear()
