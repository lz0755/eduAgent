from dataclasses import replace

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from conftest import migrate

from apps.api.seed import seed
from shared.foundation.database import connect, migration_head

COUNTS = {
    "tenant": 2, "account": 12, "membership": 12, "classroom": 4, "course": 3,
    "topic": 8, "topic_dependency": 4, "session": 0, "audit_event": 0, "alembic_version": 1,
}


@pytest.mark.case("B0-01", "rebuild", "空库升级和二次升级、重复导入均无新增对象或行")
def test_migration_and_seed(blank, observe):
    engine = connect(blank)
    try:
        assert inspect(engine).get_table_names() == []
        records = []
        for _ in range(2):
            migrate(blank)
            seed(blank)
            with engine.connect() as db:
                assert db.scalar(text("SELECT version_num FROM alembic_version")) == migration_head()
                assert set(inspect(db).get_table_names()) == set(COUNTS)
                counts = {t: db.scalar(text(f"SELECT count(*) FROM {t}")) for t in COUNTS}
                assert counts == COUNTS
                records.append(counts)
        observe(rebuild=records, revision=migration_head())
    finally:
        engine.dispose()


@pytest.mark.case("B0-01", "guard", "拒绝错误环境、库名、远端地址、未知数据和已撤权样例")
def test_seed_guard(settings, engine, observe):
    for unsafe in (replace(settings, demo=False),
                   replace(settings, database=settings.database.set(database="unrelated")),
                   replace(settings, database=settings.database.set(host="example.org")),
                   replace(settings, database=settings.database.set(query={"host": "example.org"}))):
        with pytest.raises(RuntimeError):
            seed(unsafe)
    with engine.begin() as db:
        db.execute(text("UPDATE membership SET valid_until=now() WHERE account_id='learner-a'"))
    with pytest.raises(RuntimeError, match="refusing"):
        seed(settings)
    with engine.begin() as db:
        assert db.scalar(text("SELECT valid_until FROM membership WHERE account_id='learner-a'"))
        db.execute(text("CREATE TABLE unrelated (id int)"))
    with pytest.raises(RuntimeError, match="Unrecognized"):
        seed(settings)
    observe(refused=6)


@pytest.mark.case("B0-01", "constraints", "拒绝重叠成员、跨租户、跨班依赖、自环及环路，允许相邻区间")
def test_constraints(engine, observe):
    for statement in (
        "INSERT INTO membership VALUES ('A','a1','learner-a','teacher',2,now(),NULL)",
        "INSERT INTO membership VALUES ('A','a1','teacher-b','teacher',1,now(),NULL)",
        "INSERT INTO topic_dependency VALUES ('A','db','a1','a1-1','a2-1')",
        "INSERT INTO topic_dependency VALUES ('A','db','a1','a1-1','a1-1')",
        "INSERT INTO topic_dependency VALUES ('A','db','a1','a1-1','a1-2')",
        "UPDATE audit_event SET trace_id='x'",
        "TRUNCATE audit_event",
    ):
        with pytest.raises(IntegrityError), engine.begin() as db:
            db.execute(text(statement))
    with engine.begin() as db:
        db.execute(text("""
            INSERT INTO membership VALUES ('A','a1','former','learner',2,'2025-02-01',NULL)
        """))
    observe(rejected=7, adjacent=1)
