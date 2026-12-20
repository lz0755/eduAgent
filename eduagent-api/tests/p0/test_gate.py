import subprocess
import sys

import pytest

from infra.local.verify_scope import check, commit, git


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
