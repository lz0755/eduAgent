import json
import subprocess
import sys
from types import SimpleNamespace

import pytest

from evals.p0.evidence import REQUIRED, Evidence
from infra.local.verify_scope import check, commit, git


@pytest.mark.case("B0-04", "evidence", "漏测保留逐例记录和原分母，重复登记不能提高通过数")
def test_incomplete_evidence(request, observe):
    expected = {(group, name) for group, names in REQUIRED.items() for name in names}
    evidence = Evidence()
    evidence.pytest_collection_finish(SimpleNamespace(items=[request.node, request.node]))
    result = evidence.report(0)
    rows = [json.loads(line) for line in evidence.jsonl().splitlines()]
    assert result["recommendation"] == "BLOCKED" and result["passed"] == 0
    assert result["invalid"] == [request.node.nodeid]
    assert len(rows) == result["denominator"] == result["samples"] == len(expected)
    assert {(row["case_id"], row["sample_id"]) for row in rows} == expected
    assert len(result["missing"]) == len(expected) - 1
    assert len(result["unexecuted"]) == len(expected)
    assert all(row["status"] == "NOT_RUN" and not row["actual"] for row in rows)

    filtered = Evidence()
    filtered.pytest_deselected([request.node])
    key = ("B0-04", "evidence")
    assert filtered.cases[key]["failure_reason"] == "deselected"
    assert filtered.cases[key]["expected"] == request.node.get_closest_marker("case").args[2]

    incomplete = Evidence()
    incomplete.pytest_collection_finish(SimpleNamespace(items=[request.node]))
    event = SimpleNamespace(nodeid=request.node.nodeid, when="call", passed=True, failed=False, skipped=False)
    incomplete.pytest_runtest_logreport(event)
    assert incomplete.report(0)["passed"] == 0
    assert incomplete.cases[key]["failure_reason"] == "missing observation"
    event.when, event.outcome, event.failed, event.passed = "teardown", "failed", True, False
    incomplete.pytest_runtest_logreport(event)
    assert incomplete.report(1)["failed"] == ["evidence"]
    assert incomplete.cases[key]["failure_reason"] == "teardown: failed"
    observe(rows=len(rows), missing=len(result["missing"]), duplicate=len(result["invalid"]))


@pytest.mark.case("B0-04", "negative", "原检查器拦截跨周路径与错误迁移，失败测试阻断，干净分支复核")
def test_negative_controls(tmp_path, observe):
    git(tmp_path, "init", "-q", "-b", "clean")
    (tmp_path / "AGENTS.md").write_text("P0 scope rehearsal")
    existing = tmp_path / "migrations/p0/p0_1_baseline.py"
    existing.parent.mkdir(parents=True)
    existing.write_text("# synthetic baseline")
    base = commit(tmp_path, "initial")
    test = tmp_path / "tests/p0/test_required.py"
    test.parent.mkdir(parents=True)
    test.write_text("def test_required(): assert True\n", newline="\n")
    candidate = commit(tmp_path, "valid")
    failures = {}
    for branch, path, reason in (
        ("wrong-module", "modules/materials/early.py", "outside task"),
        ("wrong-revision", "migrations/p0/p0_2_unapproved.py", "wrong migration"),
        ("rewrite-history", "migrations/p0/p0_1_baseline.py", "old migration"),
        ("policy", "tools/check_scope.py", "outside task"),
        ("cross-project", "other-project/extra.py", "outside task"),
        ("failed-test", "tests/p0/test_required.py", "1 failed"),
    ):
        git(tmp_path, "switch", "-q", "-c", branch, candidate)
        probe = tmp_path / path
        probe.parent.mkdir(parents=True, exist_ok=True)
        probe.write_text("def test_required(): assert False\n", newline="\n")
        bad = commit(tmp_path, branch)
        result = check(tmp_path, base)
        if branch == "failed-test":
            assert result.returncode == 0
            result = subprocess.run(
                [sys.executable, "-B", "-m", "pytest", "-q", "--tb=no", "-p", "no:cacheprovider",
                 "--disable-plugin-autoload", str(test)], cwd=tmp_path, capture_output=True, text=True,
            )
            assert result.returncode == 1 and reason in result.stdout
        else:
            assert result.returncode == 2 and reason in result.stderr
        failures[branch] = {"sha": bad, "exit": result.returncode, "signal": reason}
        git(tmp_path, "switch", "-q", "clean")
    assert git(tmp_path, "rev-parse", "HEAD").decode().strip() == candidate
    git(tmp_path, "diff", "--check", base, candidate)
    result = check(tmp_path, base)
    assert result.returncode == 0 and "LOCAL_PRECHECK_ONLY" in result.stdout
    assert not git(tmp_path, "status", "--short", "--untracked-files=all")
    observe(controls=failures, local_baseline=base, local_head=candidate, result=result.stdout.strip())
