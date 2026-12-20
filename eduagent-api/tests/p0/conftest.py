import secrets
from contextlib import ExitStack, contextmanager
from dataclasses import replace

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from apps.api.seed import seed
from shared.foundation.config import Settings
from shared.foundation.database import check_database, connect


@contextmanager
def temporary_db(base, source=None):
    base.require_sandbox()
    assert base.database.database == "eduagent_demo"
    name = "eduagent_test_" + secrets.token_hex(8)
    temporary = replace(base, database=base.database.set(database=name))
    temporary.require_sandbox()
    admin = connect(base)
    lookup = text("SELECT oid FROM pg_database WHERE datname=:name")
    try:
        with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as db:
            check_database(db, base)
            template = "template0"
            if source:
                source.require_sandbox()
                template = source.database.database
                assert template.startswith("eduagent_test_")
            db.execute(text(f"CREATE DATABASE {name} TEMPLATE {template} ENCODING 'UTF8'"))
            created = db.execute(lookup, {"name": name}).scalar_one()
        # The test may restart PostgreSQL. Do not hold a connection across the yield.
        try:
            yield temporary
        finally:
            with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as db:
                check_database(db, base)
                if db.scalar(lookup, {"name": name}) != created:
                    raise RuntimeError("Temporary database identity changed; refusing cleanup")
                db.execute(text(f"DROP DATABASE {name}"))
    finally:
        admin.dispose()


def migrate(settings):
    with pytest.MonkeyPatch.context() as env:
        env.setenv("DATABASE_URL", settings.database.render_as_string(hide_password=False))
        command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture(scope="session")
def baseline():
    with temporary_db(Settings.load()) as settings:
        migrate(settings)
        seed(settings)
        yield settings


@pytest.fixture
def blank():
    with temporary_db(Settings.load()) as settings:
        yield settings


@pytest.fixture
def settings(baseline):
    with temporary_db(Settings.load(), baseline) as sandbox:
        yield sandbox


@pytest.fixture
def engine(settings):
    engine = connect(settings)
    yield engine
    engine.dispose()


@pytest.fixture
def clients(settings, request):
    from apps.api.main import create_app

    with ExitStack() as stack:
        def open_client(config=settings):
            browser = stack.enter_context(TestClient(create_app(config), base_url=config.origin))

            def record(response):
                trace = response.headers["X-Trace-Id"]
                assert response.headers["Cache-Control"] == "no-store"
                assert response.headers["content-type"] == "application/json"
                if response.is_error:
                    response.read()
                    assert response.json()["trace_id"] == trace
                request.node.observations.setdefault("http", []).append({
                    "method": response.request.method, "path": response.request.url.path,
                    "status": response.status_code, "trace_id": trace,
                })

            browser.event_hooks["response"].append(record)
            return browser
        yield open_client


@pytest.fixture
def client(clients):
    return clients()


@pytest.fixture
def login(clients, settings):
    def start(account):
        browser = clients()
        response = browser.post("/sessions", json={"demo_account": account},
                                headers={"Origin": settings.origin})
        assert response.status_code == 200
        return browser
    return start


@pytest.fixture
def observe(request):
    return request.node.observations.update


def pytest_runtest_setup(item):
    item.observations = {}
