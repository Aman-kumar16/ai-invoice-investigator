from alembic import context

from invoice_investigator.db.session import engine
from invoice_investigator.db.v1.models import Base


def migrate(connection):
    if connection.dialect.name != "postgresql":
        raise RuntimeError("The V1 database requires PostgreSQL.")
    context.configure(
        connection=connection, target_metadata=Base.metadata, compare_server_default=True
    )
    with context.begin_transaction():
        context.run_migrations()


connection = context.config.attributes.get("connection")
if connection is not None:
    migrate(connection)
else:
    with engine().connect() as connection:
        migrate(connection)
