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
    for response in denied:
        assert response.status_code == 404
        assert response.json() == {
            "code": "NOT_FOUND", "retryable": False, "trace_id": response.headers["X-Trace-Id"]
        }
    assert student.get("/me").json()["memberships"] == []
    observe(statuses=[visible.status_code, *(r.status_code for r in denied)])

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
        db.execute(text("UPDATE membership SET permission_revision=2 WHERE account_id='teacher-a'"))
        db.execute(text("UPDATE membership SET permission_revision=2, valid_until=now() "
                        "WHERE account_id='learner-a'"))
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
            ("learner-a", "A", "deny", "NO_ACTIVE_MEMBERSHIP_FOR_TARGET"),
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
    assert browser.get("/me").status_code == 200
    with engine.begin() as db:
        db.execute(text("UPDATE session SET expires_at=now()"))
    assert browser.get("/me").status_code == 401
    assert browser.get("/courses/db/topics?class_id=a1").status_code == 401
    assert browser.delete("/sessions").status_code == 401
    observe(expired_requests=3)
