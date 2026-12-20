import pytest
from sqlalchemy import text

from apps.api.main import create_app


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
