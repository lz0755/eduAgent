from alembic import context
from sqlalchemy import text

from shared.foundation.config import Settings
from shared.foundation.database import check_database, connect, version_locations

settings = Settings.load()
engine = connect(settings)
context.script.version_locations = version_locations()
with engine.begin() as connection:
    check_database(connection, settings)
    # Do not adopt an unrelated schema on the first invocation.
    tables = set(connection.scalars(text(
        "SELECT tablename FROM pg_tables WHERE schemaname='public'"
    )))
    if tables and "alembic_version" not in tables:
        raise RuntimeError("Refusing a nonempty, unmanaged database")
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
