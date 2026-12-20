import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from dataclasses import replace
from unittest.mock import patch

import httpx
import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from conftest import migrate

from apps.api.seed import seed
from shared.foundation.config import Settings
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


@pytest.mark.case("B0-02", "paired-classes", "独立样例中两种角色可切双班，单班撤权不影响另一会话")
def test_paired_classes(blank, settings, clients, observe):
    demo = clients(settings)
    absent = demo.post("/sessions", json={"demo_account": "switch-teacher-a"}, headers={"Origin": settings.origin})
    assert absent.status_code == 401 and "set-cookie" not in absent.headers
    migrate(blank)
    seed(blank, profile="joint")
    seed(blank, profile="joint")
    with pytest.raises(RuntimeError, match="refusing"):
        seed(blank)
    with pytest.raises(RuntimeError, match="refusing"):
        seed(settings, profile="joint")

    student, teacher = clients(blank), clients(blank)
    path = "/courses/db/topics?class_id="
    for browser, name, role in ((student, "switch-a", "learner"), (teacher, "switch-teacher-a", "teacher")):
        response = browser.post("/sessions", json={"demo_account": name}, headers={"Origin": blank.origin})
        assert response.status_code == 200
        memberships = browser.get("/me").json()["memberships"]
        assert [(m["class_id"], m["class_name"], m["role"]) for m in memberships] == [
            ("a1", "甲班", role), ("a2", "乙班", role)
        ]
        for classroom, marker in (("a1", "A1"), ("a2", "A2")):
            result = browser.get(path + classroom).json()
            assert [t["title"] for t in result["topics"]] == [f"事务 {marker}", f"隔离 {marker}"]

    engine = connect(blank)
    try:
        with engine.begin() as db:
            assert db.scalar(text("SELECT count(*) FROM account")) == 13
            assert db.scalar(text("SELECT count(*) FROM membership")) == 14
            assert set(db.scalars(text("SELECT fixture_version FROM tenant"))) == {"p0-joint-1"}
            db.execute(text("""
                UPDATE membership SET valid_until=now(), permission_revision=2
                WHERE tenant_id='A' AND account_id='switch-teacher-a' AND class_id='a2'
            """))
        replay = teacher.get(path + "a2")
        assert replay.status_code == 404 and "topics" not in replay.json()
        assert teacher.get(path + "a1").status_code == student.get(path + "a2").status_code == 200
        assert [m["class_id"] for m in teacher.get("/me").json()["memberships"]] == ["a1"]
        with pytest.raises(RuntimeError, match="refusing"):
            seed(blank, profile="joint")
        with engine.connect() as db:
            assert db.execute(text("SELECT actor_id, reason_code FROM audit_event WHERE trace_id=:id"),
                              {"id": replay.headers["X-Trace-Id"]}).one() == ("switch-teacher-a", "MEMBERSHIP_ENDED")
        observe(fixture="p0-joint-1", accounts=13, memberships=14, denied=replay.headers["X-Trace-Id"])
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
        "DELETE FROM audit_event",
        "TRUNCATE audit_event",
    ):
        with pytest.raises(IntegrityError), engine.begin() as db:
            db.execute(text(statement))
    with engine.begin() as db:
        db.execute(text("""
            INSERT INTO membership VALUES ('A','a1','former','learner',2,'2025-02-01',NULL)
        """))
    observe(rejected=8, adjacent=1)


@contextmanager
def api_process(settings):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    env = {**os.environ, "DATABASE_URL": settings.database.render_as_string(hide_password=False)}
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "apps.api.main:app", "--host", "127.0.0.1",
         "--port", str(port), "--no-access-log"],
        env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False) as browser:
            for _ in range(100):
                if proc.poll() is not None:
                    pytest.fail("API stopped before readiness")
                try:
                    if browser.get("/health/ready").status_code == 200:
                        break
                except httpx.ConnectError:
                    pass
                time.sleep(0.1)
            else:
                pytest.fail("API did not become ready")
            yield proc.pid, browser
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)


@pytest.mark.case("B0-01", "restart", "重启真实 API 后原会话有效，注销后再次重启仍拒绝")
def test_restart(settings, engine, observe):
    pids, traces = [], []
    with api_process(settings) as (pid, browser):
        pids.append(pid)
        response = browser.post("/sessions", json={"demo_account": "learner-a"},
                                headers={"Origin": settings.origin})
        assert response.status_code == 200
        traces.append(response.headers["X-Trace-Id"])
        cookie = response.headers["set-cookie"].split(";")[0]
    seed(settings)
    with api_process(settings) as (pid, browser):
        pids.append(pid)
        response = browser.get("/me", headers={"Cookie": cookie})
        assert response.status_code == 200 and response.json()["account_id"] == "learner-a"
        traces.append(response.headers["X-Trace-Id"])
        response = browser.delete("/sessions", headers={"Cookie": cookie,
                                  "X-CSRF-Token": response.json()["csrf_token"]})
        assert response.status_code == 200
        traces.append(response.headers["X-Trace-Id"])
    with api_process(settings) as (pid, browser):
        pids.append(pid)
        r = browser.get("/me", headers={"Cookie": cookie})
        assert r.status_code == 401
        traces.append(r.headers["X-Trace-Id"])
    with engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM session")) == 1
        assert db.scalar(text("SELECT count(*) FROM session WHERE revoked_at IS NULL")) == 0
        assert db.scalar(text("SELECT count(*) FROM audit_event WHERE trace_id=ANY(:ids)"),
                         {"ids": traces}) == 4
    observe(api_pids=pids, traces=traces, session_rows=1, active=0)


@pytest.mark.case("B0-01", "unmanaged", "异常迁移释放连接池且不接管非空库")
def test_migration_cleanup(blank, observe):
    engine = connect(blank)
    try:
        with engine.begin() as db:
            db.execute(text("CREATE TABLE unrelated(x int)"))
        with patch("shared.foundation.database.connect", return_value=engine), \
                patch.object(engine, "dispose", wraps=engine.dispose) as release:
            with pytest.raises(RuntimeError, match="unmanaged"):
                migrate(blank)
            release.assert_called_once()
        assert inspect(engine).get_table_names() == ["unrelated"]
        observe(disposals=1)
    finally:
        engine.dispose()


@pytest.mark.case("B0-01", "configuration", "拒绝连接覆盖与无效来源端口")
def test_sandbox_configuration(monkeypatch, observe):
    for key in ("PGHOSTADDR", "PGSERVICE", "PGSERVICEFILE", "PGOPTIONS"):
        with monkeypatch.context() as env:
            env.setenv(key, "invalid")
            with pytest.raises(RuntimeError):
                Settings.load().require_sandbox()
    for port in ("", "abc", "65536", "0"):
        monkeypatch.setenv("DEMO_ORIGIN", "http://127.0.0.1:" + port)
        with pytest.raises(ValueError):
            Settings.load()
    observe(invalid_settings=8)
