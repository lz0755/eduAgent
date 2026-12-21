"""Run the P0.1 joint fixture on loopback. No test controls are installed on the API."""

import argparse
from collections import Counter
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import subprocess
from threading import Thread
import time

from sqlalchemy import text
import uvicorn

from apps.api.seed import seed
from modules.foundation.fixtures import VERSIONS
from modules.foundation.service import digest
from shared.foundation.config import Settings
from shared.foundation.database import check_database
from tests.p0.conftest import migrate, temporary_db

ACTORS = {"learner": "switch-a", "teacher": "switch-teacher-a"}
CLASSES = {"A": "a1", "B": "a2"}
ACTIONS = {
    ("GET", "/api/me"): "readIdentity",
    ("POST", "/api/sessions"): "createSession",
    ("DELETE", "/api/sessions"): "deleteSession",
    ("GET", "/api/courses/{id}/topics"): "readTopics",
}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def change_membership(db, revoke, previous_revision):
    # Both browser contexts must be active in the same isolated fixture.
    active = db.scalars(text("SELECT account_id FROM session WHERE revoked_at IS NULL")).all()
    require(sorted(active) == sorted(ACTORS.values()), "Expected a pair of independent sessions")
    revision = db.execute(text("""
        UPDATE membership SET valid_until=CASE WHEN :revoke THEN clock_timestamp() ELSE NULL END,
                              permission_revision=permission_revision+1
        WHERE tenant_id='A' AND class_id='a2' AND account_id='switch-teacher-a' AND role='teacher'
          AND permission_revision=:previous AND (valid_until IS NULL)=:revoke
        RETURNING permission_revision
    """), {"revoke": revoke, "previous": previous_revision}).scalar_one()
    require(revision == previous_revision + 1, "Unexpected membership revision")
    return revision


def audit(db, observations):
    rows = db.execute(text("""
        SELECT trace_id, tenant_id, actor_id, action, object_ref, decision, reason_code FROM audit_event
    """)).all()
    events = {row.trace_id: row for row in rows}
    require(len(events) == len(rows) == len(observations), "Audit and observation counts disagree")
    reasons = Counter()
    for item in observations:
        row = events.pop(item["trace"], None)
        action = ACTIONS.get((item["method"], item["path"]))
        require(row is not None and row.action == action, "Unexpected, missing or repeated trace")
        status = item["status"]
        guest = status == 401
        actor = ACTORS[item["role"]]
        require((row.tenant_id, row.actor_id) == ((None, None) if guest else ("A", actor)),
                "Unexpected identity or tenant")
        if status == 200:
            reason = "OK"
        elif guest and action in ("createSession", "readIdentity"):
            reason = "INVALID_ACCOUNT" if action == "createSession" else "MISSING_OR_MALFORMED_SESSION"
        elif status == 404 and action == "readTopics" and item["role"] == "teacher" and item["target"] == "B":
            reason = "MEMBERSHIP_ENDED"
        else:
            raise RuntimeError("Unexpected response")
        require(row.reason_code == reason and row.decision == ("allow" if status == 200 else "deny"),
                "Audit decision or reason mismatch")
        expected = "session"
        if action == "readTopics":
            expected = "course/" + digest("db\0" + CLASSES[item["target"]]).hex()[:24]
            if status == 200:
                expected += f"/r{item['revision']}"
        require(row.object_ref == expected, "Target or permission revision mismatch")
        reasons[reason] += 1
    total, active = db.execute(text("""
        SELECT count(*), count(*) FILTER (WHERE revoked_at IS NULL) FROM session
    """)).one()
    require(not events and total == 8 and active == 0 and reasons["MEMBERSHIP_ENDED"] == 2
            and reasons["INVALID_ACCOUNT"] == 2, "Incomplete two-viewport exercise")
    return dict(matched=len(rows), sessions=total, active_sessions=active, reasons=dict(reasons),
                revoked_denials=reasons["MEMBERSHIP_ENDED"])


def wait_for(folder, server_thread, ready, seconds=120):
    end = time.monotonic() + seconds
    while not ready():
        if not server_thread.is_alive() or (folder / "abort").exists() or time.monotonic() > end:
            raise RuntimeError("Joint exercise stopped or timed out")
        time.sleep(0.1)


def exercise(settings, folder):
    from apps.api.main import create_app
    from infra.local.export import SOURCE, schema_bytes

    app = create_app(settings)
    engine = app.state.engine
    schema = schema_bytes(app)
    require(schema == SOURCE.read_bytes(), "Unexpected OpenAPI bytes")
    # Only the fixed four transitions below can affect this process's new test DB.
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=18000, access_log=False))
    thread = Thread(target=server.run, daemon=True)
    thread.start()
    try:
        wait_for(folder, thread, lambda: server.started, seconds=10)
        changes = subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=all", "--", "."])
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        metadata = dict(fixture=VERSIONS["joint"], migration=app.state.head, contract_version=app.version,
                        schema_sha256=hashlib.sha256(schema).hexdigest(), runtime_sha=None if changes else head)
        (folder / "ready.tmp").write_text(json.dumps(metadata), encoding="utf-8")
        (folder / "ready.tmp").rename(folder / "ready.json")
        print("P0.1 joint fixture ready", flush=True)
        revision = 1
        for width in (1280, 390):
            for action in ("revoke", "restore"):
                step = f"{action}-{width}"
                wait_for(folder, thread, (folder / (step + ".request")).is_file)
                with engine.begin() as db:
                    check_database(db, settings, app.state.head)
                    revision = change_membership(db, action == "revoke", revision)
                (folder / (step + ".done")).touch(exist_ok=False)
        wait_for(folder, thread, (folder / "audit.request").is_file)
        observations = json.loads((folder / "http.json").read_text(encoding="utf-8"))
        with engine.begin() as db:
            db.execute(text("SET TRANSACTION READ ONLY"))
            check_database(db, settings, app.state.head)
            summary = audit(db, observations)
        (folder / "audit.json").write_text(json.dumps({**metadata, **summary}, indent=2), encoding="utf-8")
        print(json.dumps(summary), flush=True)
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        require(not thread.is_alive(), "Joint service did not stop")
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exchange", type=Path, help="New absolute directory for this run only")
    folder = parser.parse_args().exchange
    if not folder.is_absolute() or folder.exists():
        parser.error("A fresh absolute exchange directory is required")
    base = Settings.load()
    base.require_sandbox()
    require(base.database.database == "eduagent_demo", "A dedicated local demo cluster is required")
    folder.mkdir(mode=0o700)
    try:
        with temporary_db(base) as sandbox:
            sandbox = replace(sandbox, origin="http://127.0.0.1:15173")
            require(sandbox.database.database.startswith("eduagent_test_"), "Expected a new test database")
            migrate(sandbox)
            seed(sandbox, profile="joint")
            exercise(sandbox, folder)
        # Only acknowledge success after the service has stopped and the test DB is gone.
        (folder / "audit.done").touch(exist_ok=False)
    except BaseException:
        (folder / "failed").touch()
        raise


if __name__ == "__main__":
    main()
