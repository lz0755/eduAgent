from alembic import context
from sqlalchemy import text

from shared.foundation.config import Settings
from shared.foundation.database import check_database, connect, version_locations

settings = Settings.load()
engine = connect(settings)
context.script.version_locations = version_locations()
try:
    with engine.begin() as connection:
        check_database(connection, settings)
        objects = set(connection.scalars(text("""
            SELECT relname FROM pg_class WHERE relnamespace='public'::regnamespace
              AND relkind IN ('r','v','m','f','S','p')
        """)))
        if objects and ("alembic_version" not in objects or not connection.scalar(
                text("SELECT EXISTS(SELECT 1 FROM public.alembic_version)"))):
            raise RuntimeError("Refusing a nonempty, unmanaged database")
        context.configure(connection=connection)
        with context.begin_transaction():
            context.run_migrations()
finally:
    engine.dispose()
