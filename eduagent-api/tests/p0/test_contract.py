import hashlib
import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator
from sqlalchemy import text

from infra.local.export import SOURCE, schema_bytes

OPS = {("POST", "/sessions"), ("DELETE", "/sessions"), ("GET", "/me"),
       ("GET", "/courses/{id}/topics")}


@pytest.mark.case("B0-01", "contract", "OpenAPI 字节、权限、四个操作及八个样例与服务一致")
def test_contract(clients, login, settings, observe):
    service = clients().app
    data = SOURCE.read_bytes()
    assert schema_bytes(service) == data
    spec = json.loads(data)
    assert spec["openapi"].startswith("3.1.")
    assert spec["info"]["version"] == "0.1.0-rc.1"
    assert {(m.upper(), p) for p, methods in spec["paths"].items() for m in methods} == OPS
    assert spec["components"]["securitySchemes"]["APIKeyCookie"]["in"] == "cookie"
    covered = set()
    for example in sorted(Path("contracts/examples/p0").glob("*.json")):
        doc = json.loads(example.read_bytes())
        method, path = doc["method"], doc["path"]
        operation = spec["paths"][path][method.lower()]
        assert bool(operation.get("security")) == (method != "POST")
        if path == "/sessions":
            expected = "Origin" if method == "POST" else "X-CSRF-Token"
            assert any(p["required"] and p["name"] == expected and p["in"] == "header"
                       for p in operation["parameters"])
        assert len(doc["examples"]) == 2
        assert doc["examples"][0]["status"] == 200 and doc["examples"][1]["status"] >= 400
        for case in doc["examples"]:
            req = case["request"]
            client = login(req["as"]) if "as" in req else clients()
            headers = req.get("headers", {}).copy()
            if headers.get("Origin") == "http://127.0.0.1:5173":
                headers["Origin"] = settings.origin
            if "X-CSRF-Token" in headers:
                headers["X-CSRF-Token"] = client.get("/me").json()["csrf_token"]
            if "body" in req:
                schema = operation["requestBody"]["content"]["application/json"]["schema"]
                Draft202012Validator({**schema, "components": spec["components"]}).validate(req["body"])
            response = client.request(method, path.format(**req), headers=headers,
                                      params={k: req[k] for k in ["class_id"] if k in req},
                                      json=req.get("body"))
            assert response.status_code == case["status"]
            documented = operation["responses"][str(response.status_code)]
            assert documented["headers"]["X-Trace-Id"]["required"]
            if response.is_success and path == "/sessions":
                assert "Set-Cookie" in response.headers and "Set-Cookie" in documented["headers"]
            result = response.json()
            schema = documented["content"]["application/json"]["schema"]
            validator = Draft202012Validator({**schema, "components": spec["components"]})
            validator.validate(result)
            validator.validate(case["body"])
            if "csrf_token" in result:
                assert result["csrf_token"]
                result["csrf_token"] = "<redacted>"
            if "trace_id" in result:
                result["trace_id"] = case["headers"]["X-Trace-Id"]
            assert result == case["body"]
        covered.add((method, path))
    assert covered == OPS
    observe(schema_sha256=hashlib.sha256(data).hexdigest(), operations=len(covered), examples=8)


@pytest.mark.case("B0-01", "health", "进程存活不依赖库，迁移不一致时阻断业务并返回 503")
def test_readiness(client, engine, observe):
    assert client.get("/health/ready").status_code == 200
    for path in ("/api/me", "/v1/me", "/unknown", "/docs", "/openapi.json"):
        assert client.get(path).status_code == 404
    with engine.begin() as db:
        db.execute(text("UPDATE alembic_version SET version_num='outdated'"))
    assert client.get("/health/live").status_code == 200
    assert client.get("/health/ready").status_code == 503
    r = client.post("/sessions", json={"demo_account": "learner-a"},
                    headers={"Origin": client.app.state.settings.origin})
    assert r.status_code == 503 and r.json()["retryable"]
    with engine.connect() as db:
        assert db.scalar(text("SELECT count(*) FROM session")) == 0
    observe(session_writes=0)
