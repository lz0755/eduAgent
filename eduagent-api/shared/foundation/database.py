from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text

from shared.foundation.config import Settings

ROOT = Path(__file__).resolve().parents[2]


def version_locations():
    return [str(path) for path in sorted((ROOT / "migrations").glob("p[0-9]*")) if path.is_dir()]


def migration_head():
    config = Config(str(ROOT / "alembic.ini"))
    script = ScriptDirectory.from_config(config)
    script.version_locations = version_locations()
    return script.get_current_head()


def connect(settings: Settings):
    settings.require_sandbox()
    return create_engine(settings.database, hide_parameters=True, pool_pre_ping=True,
                         connect_args={"connect_timeout": 3, "options": "-c timezone=UTC -c statement_timeout=5000"})


def check_database(db, settings, head=None):
    settings.require_sandbox()
    if db.scalar(text("SELECT current_database()")) != settings.database.database:
        raise RuntimeError("Wrong database")
    if head:
        revisions = db.scalars(text("SELECT version_num FROM alembic_version")).all()
        if revisions != [head]:
            raise RuntimeError("Unexpected migration revision")
