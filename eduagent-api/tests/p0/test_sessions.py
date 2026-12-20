import hashlib
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import pytest
from sqlalchemy import text

from shared.foundation.http import COOKIE


@pytest.mark.case("B0-02", "class-replay", "本班可见，跨班、跨租户、撤权重放均为 404")
def test_class_and_tenant_replay(login, engine, observe):
    student = login("learner-a")
    path = "/courses/db/topics"
    visible = student.get(path, params={"class_id": "a1"})
    assert visible.status_code == 200
    assert [t["title"] for t in visible.json()["topics"]] == ["事务 A1", "隔离 A1"]
    denied = [
        student.get(path, params={"class_id": "a2"}),
        student.get("/courses/other/topics", params={"class_id": "b1"}),
    ]
    with engine.begin() as db:
        db.execute(text("""
            UPDATE membership SET valid_until=now(), permission_revision=2
            WHERE tenant_id='A' AND account_id='learner-a' AND class_id='a1'
        """))
    denied.append(student.get(path, params={"class_id": "a1"}))
    with engine.begin() as db:
        db.execute(text("""
            INSERT INTO membership (tenant_id, class_id, account_id, role, permission_revision, valid_from)
            VALUES ('A', 'a1', 'learner-a', 'learner', 3, now() + interval '1 day')
        """))
    denied.append(student.get(path, params={"class_id": "a1"}))
    for response in denied:
        assert response.status_code == 404
        assert response.json() == {
            "code": "NOT_FOUND", "retryable": False, "trace_id": response.headers["X-Trace-Id"]
        }
    assert student.get("/me").json()["memberships"] == []
    with engine.connect() as db:
        reasons = [db.scalar(text("SELECT reason_code FROM audit_event WHERE trace_id=:id"),
                            {"id": r.headers["X-Trace-Id"]}) for r in denied]
    observe(statuses=[visible.status_code, *(r.status_code for r in denied)], reasons=reasons)
    assert reasons == ["NOT_CLASS_MEMBER", "TARGET_NOT_IN_TENANT", "MEMBERSHIP_ENDED", "MEMBERSHIP_PENDING"]


@pytest.mark.case("B0-03", "waiting-reader", "等待中的请求获锁时已撤权，身份不含原班，知识点拒绝")
def test_membership_recheck_after_lock(login, engine, observe):
    student, teacher = login("learner-a"), login("teacher-a")
    with ThreadPoolExecutor(max_workers=2) as pool:
        with engine.begin() as db:
            rows = db.execute(text("""
                SELECT account_id FROM membership
                WHERE tenant_id='A' AND class_id='a1' AND account_id IN ('learner-a','teacher-a')
                FOR UPDATE
            """)).all()
            assert len(rows) == 2
            identity = pool.submit(student.get, "/me")
            topics = pool.submit(teacher.get, "/courses/db/topics?class_id=a1")
            # Observe actual lock waits before revocation; a sleep alone would allow a false pass.
            deadline = time.monotonic() + 4
            while db.scalar(text("""
                SELECT count(DISTINCT pid) FROM pg_locks
                WHERE NOT granted AND pg_backend_pid() = ANY(pg_blocking_pids(pid))
            """)) < 2:
                if time.monotonic() > deadline:
                    pytest.fail("Both requests must be waiting for the membership locks")
                time.sleep(0.01)
            db.execute(text("""
                UPDATE membership SET valid_until=clock_timestamp(), permission_revision=2
                WHERE tenant_id='A' AND class_id='a1' AND account_id IN ('learner-a','teacher-a')
            """))
        me, content = identity.result(), topics.result()
    assert me.status_code == 200
    membership_count = len(me.json()["memberships"])
    with engine.connect() as db:
        reason = db.scalar(text("SELECT reason_code FROM audit_event WHERE trace_id=:id"),
                           {"id": content.headers["X-Trace-Id"]})
    observe(waiting_readers=2, memberships=membership_count, topics=content.status_code, reason=reason)
    assert (membership_count, content.status_code, reason) == (0, 404, "MEMBERSHIP_ENDED")
    assert content.json()["code"] == "NOT_FOUND" and "topics" not in content.json()


@pytest.mark.case("B0-03", "audit-rollback", "审计写入失败时轮换和退出全量回滚，不发 Cookie")
def test_audit_rollback(login, engine, settings, observe, caplog):
    browser = login("learner-a")
    csrf = browser.get("/me").json()["csrf_token"]
    with engine.begin() as db:
        # Only this disposable test database rejects new session audit rows.
        db.execute(text("ALTER TABLE audit_event ADD CONSTRAINT reject_writes "
                        "CHECK (action = 'readIdentity') NOT VALID"))
    switch = browser.post("/sessions", json={"demo_account": "teacher-b"},
                          headers={"Origin": settings.origin})
    logout = browser.delete("/sessions", headers={"X-CSRF-Token": csrf})
    for response in (switch, logout):
        assert response.status_code == 503 and response.json()["retryable"]
        assert "set-cookie" not in response.headers
        assert response.headers["X-Trace-Id"] in caplog.text
    assert not any(value in caplog.text for value in (csrf, browser.cookies[COOKIE], "teacher-b"))
    assert browser.get("/me").json()["account_id"] == "learner-a"
    with engine.connect() as db:
        assert db.execute(text("SELECT account_id, revoked_at FROM session")).all() == [("learner-a", None)]
        assert db.scalar(text("SELECT count(*) FROM audit_event")) == 3
    observe(active_sessions=1, rotations=0, revocations=0, audit_rows=3)


@pytest.mark.case("B0-02", "login", "仅允许演示来源和已登记身份，错误无会话写入")
def test_origin_and_impersonation(client, clients, settings, engine, observe):
    body = {"demo_account": "learner-a"}
    good = {"Origin": settings.origin}
    for headers in ({}, {"Origin": "null"}, {"Origin": settings.origin + ".invalid"},
                    [("origin", settings.origin), ("origin", settings.origin)]):
        assert client.post("/sessions", json=body, headers=headers).status_code == 403
    for key in ["role", "account_id", "tenant_id", "class_id"]:
        r = client.post("/sessions", headers=good, json={**body, key: "secret-value"})
        assert r.status_code == 422 and "secret-value" not in r.text and r.json()["fields"]
    assert client.post("/sessions", json={"demo_account": "missing"}, headers=good).status_code == 401
    assert client.post("/sessions", content=b"{", headers=good).status_code == 422
    off = clients(replace(settings, demo=False))
    assert off.post("/sessions", json=body, headers=good).status_code == 405
    assert "post" not in off.app.openapi()["paths"]["/sessions"]
    with engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM session")) == 0
        assert db.scalar(text("SELECT count(*) FROM audit_event WHERE decision='deny'")) == 10
    observe(sessions=0, denials=10)


@pytest.mark.case("B0-02", "matrix", "同名课、同编号与多班切换只显示授权范围")
def test_matrix(login, observe):
    expected = {
        "learner-a": [("db", "a1", "A1")],
        "switch-a": [("db", "a1", "A1"), ("db", "a2", "A2")],
        "teacher-b": [("db", "a1", "B1")],
        "learner-b2": [("other", "b1", "B2")],
        "former": [], "unassigned": [],
    }
    for actor, grants in expected.items():
        client = login(actor)
        me = client.get("/me").json()
        assert me["account_id"] == actor
        assert [(m["course_id"], m["class_id"]) for m in me["memberships"]] == [
            (c, k) for c, k, _ in grants
        ]
        for course, classroom, marker in grants:
            response = client.get(f"/courses/{course}/topics", params={"class_id": classroom})
            assert response.status_code == 200
            t1, t2 = response.json()["topics"]
            assert t1["title"] == f"事务 {marker}" and t2["title"] == f"隔离 {marker}"
            assert t1["prerequisites"] == [] and t2["prerequisites"] == [t1["topic_id"]]
        if not grants:
            assert client.get("/courses/db/topics?class_id=a1").status_code == 404
    client = login("teacher-a")
    for query in ("", "?class_id=", "?class_id=a1&class_id=a2", "?class_id=a1&tenant_id=B",
                  "?class_id=a1&role=teacher"):
        assert client.get("/courses/db/topics" + query).status_code == 422
    assert client.get("/courses/other/topics?class_id=a1").status_code == 404
    observe(matrix=expected)


@pytest.mark.case("B0-03", "csrf", "拒绝缺失、错误和他人令牌，退出一次生效，旧凭据失效")
def test_csrf_and_logout(login, clients, engine, observe):
    student, teacher = login("learner-a"), login("teacher-a")
    token = student.cookies[COOKIE]
    mine = student.get("/me").json()["csrf_token"]
    other = teacher.get("/me").json()["csrf_token"]
    assert mine != other
    counts = []
    for headers in ({}, {"X-CSRF-Token": "invalid"}, {"X-CSRF-Token": other},
                    [("X-CSRF-Token", mine), ("X-CSRF-Token", mine)]):
        assert student.delete("/sessions", headers=headers).status_code == 403
        with engine.connect() as db:
            counts.append(db.scalar(text("SELECT count(*) FROM session WHERE revoked_at IS NOT NULL")))
    assert counts == [0] * 4
    assert student.get("/me").status_code == 200
    r = student.delete("/sessions", headers={"X-CSRF-Token": mine})
    assert r.status_code == 200 and r.json() == {"ok": True}
    assert "Max-Age=0" in r.headers["set-cookie"] and COOKIE not in student.cookies
    replay = clients()
    replay.cookies.set(COOKIE, token)
    assert replay.get("/me").status_code == 401
    assert replay.delete("/sessions", headers={"X-CSRF-Token": mine}).status_code == 401
    assert teacher.get("/me").status_code == 200
    with engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM session WHERE revoked_at IS NOT NULL")) == 1
        assert db.scalar(text("SELECT count(*) FROM audit_event WHERE decision='allow' AND action='deleteSession'")) == 1
        for table in ("session", "audit_event"):
            snapshot = str(db.execute(text(f"SELECT * FROM {table}")).all())
            assert token not in snapshot and mine not in snapshot and other not in snapshot
    observe(revocations=counts + [1, 1], successful_logouts=1)


@pytest.mark.case("B0-03", "revision", "按当前角色和修订授权，撤权审计与响应逐一匹配")
def test_audit(login, engine, observe):
    teacher, student = login("teacher-a"), login("learner-a")
    path = "/courses/db/topics?class_id=a1"
    checks = []
    for browser, role in ((student, "learner"), (teacher, "teacher")):
        assert browser.get("/me").json()["memberships"][0]["role"] == role
        checks.append(browser.get(path))
    with engine.begin() as db:
        db.execute(text("UPDATE membership SET permission_revision=2 WHERE tenant_id='A' AND account_id='teacher-a'"))
        db.execute(text("UPDATE membership SET permission_revision=2, valid_until=now() "
                        "WHERE tenant_id='A' AND account_id='learner-a'"))
    assert teacher.get("/me").json()["memberships"][0]["permission_revision"] == 2
    checks.extend([student.get(path), teacher.get(path)])
    assert [r.status_code for r in checks] == [200, 200, 404, 200]
    with engine.connect() as db:
        rows = [db.execute(text("""
            SELECT actor_id, tenant_id, decision, reason_code, object_ref
            FROM audit_event WHERE trace_id=:trace AND action='readTopics'
        """), {"trace": r.headers["X-Trace-Id"]}).one() for r in checks]
        assert [r[:4] for r in rows] == [
            ("learner-a", "A", "allow", "OK"), ("teacher-a", "A", "allow", "OK"),
            ("learner-a", "A", "deny", "MEMBERSHIP_ENDED"),
            ("teacher-a", "A", "allow", "OK"),
        ]
        assert rows[-1].object_ref.endswith("/r2")
        assert db.scalar(text("SELECT count(*) FROM topic")) == 8
    observe(audit=[dict(r._mapping) for r in rows])


@pytest.mark.case("B0-03", "expiry", "旧凭据、过期会话和无效会话返回 401，HTTPS 设置 Secure")
def test_expiry(clients, engine, settings, observe):
    origin = "https://127.0.0.1:5173"
    browser = clients(replace(settings, origin=origin))
    assert browser.get("/me").status_code == 401
    r = browser.post("/sessions", json={"demo_account": "learner-a"}, headers={"Origin": origin})
    assert r.status_code == 200
    assert all(part in r.headers["set-cookie"] for part in ("HttpOnly", "Secure", "SameSite=lax", "Max-Age=3600"))
    old = browser.cookies[COOKIE]
    assert browser.post("/sessions", json={"demo_account": "teacher-a"}, headers={"Origin": origin}).status_code == 200
    previous = clients()
    previous.cookies.set(COOKIE, old)
    assert previous.get("/me").status_code == 401
    csrf = browser.get("/me").json()["csrf_token"]
    with engine.begin() as db:
        db.execute(text("UPDATE session SET expires_at=now()"))
    assert browser.get("/me").status_code == 401
    assert browser.get("/courses/db/topics?class_id=a1").status_code == 401
    assert browser.delete("/sessions", headers={"X-CSRF-Token": csrf}).status_code == 401
    browser.post("/sessions", json={"demo_account": "teacher-a"}, headers={"Origin": origin})
    csrf = browser.get("/me").json()["csrf_token"]
    logout = browser.delete("/sessions", headers={"X-CSRF-Token": csrf})
    assert logout.status_code == 200 and "Secure" in logout.headers["set-cookie"]
    observe(expired_requests=3)


@pytest.mark.case("B0-03", "ambiguous", "同一请求出现多个同名会话凭据一律拒绝，原会话不变")
def test_ambiguous_cookie(login, client, settings, engine, observe):
    a, b = login("learner-a"), login("teacher-b")
    first, second = [f"{COOKIE}={browser.cookies[COOKIE]}" for browser in (a, b)]
    traces = []
    for headers in ([("cookie", first + "; " + second)], [("cookie", first), ("cookie", second)]):
        read = client.get("/me", headers=headers)
        topics = client.get("/courses/db/topics?class_id=a1", headers=headers)
        delete = client.delete("/sessions", headers=headers)
        switch = client.post("/sessions", headers=headers + [("Origin", settings.origin)],
                             json={"demo_account": "learner-b"})
        for response in (read, topics, delete, switch):
            assert response.status_code == 401 and response.json()["code"] == "INVALID_SESSION"
            assert "set-cookie" not in response.headers
            traces.append(response.headers["X-Trace-Id"])
    with engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM session")) == 2
        assert db.scalar(text("SELECT count(*) FROM session WHERE revoked_at IS NOT NULL")) == 0
        assert db.scalar(text("""
            SELECT count(*) FROM audit_event WHERE trace_id=ANY(:ids)
              AND decision='deny' AND reason_code='AMBIGUOUS_SESSION' AND actor_id IS NULL
        """), {"ids": traces}) == 8
    observe(active_sessions=2, ambiguous_denials=len(traces))


@pytest.mark.case("B0-03", "actor", "先校验会话，带身份记录字段错误，角色实时刷新，切换可审计")
def test_identity_audit(client, login, engine, settings, observe):
    assert client.get("/me?unknown=1").status_code == 401
    browser = login("learner-a")
    invalid = [browser.get("/courses/db/topics" + q) for q in ("?class_id=a1&role=teacher", "?class_id=")]
    with engine.begin() as db:
        for response in invalid:
            assert response.status_code == 422
            assert db.scalar(text("SELECT actor_id FROM audit_event WHERE trace_id=:id"),
                             {"id": response.headers["X-Trace-Id"]}) == "learner-a"
        db.execute(text("UPDATE membership SET role='teacher',permission_revision=2 "
                        "WHERE tenant_id='A' AND account_id='learner-a'"))
    membership = browser.get("/me").json()["memberships"][0]
    assert (membership["role"], membership["permission_revision"]) == ("teacher", 2)
    switched = browser.post("/sessions", json={"demo_account": "teacher-b"}, headers={"Origin": settings.origin})
    with engine.connect() as db:
        reason, previous = db.execute(text("SELECT reason_code, object_ref FROM audit_event WHERE trace_id=:id"),
                                      {"id": switched.headers["X-Trace-Id"]}).one()
    assert reason == "SESSION_ROTATED"
    assert previous == "previous-actor/" + hashlib.sha256(b"A\0learner-a").hexdigest()[:24]
    observe(switch_reason=reason, revision=2)
