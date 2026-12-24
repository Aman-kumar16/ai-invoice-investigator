from alembic import context

from invoice_investigator.db import models  # noqa: F401 - register all mapped tables
from invoice_investigator.db.session import Base, engine

with engine().connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
