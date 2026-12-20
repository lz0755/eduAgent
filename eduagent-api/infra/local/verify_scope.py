"""Run the original path checker against an isolated backend-only Git snapshot.

This is a local rehearsal. It cannot issue permits or replace protected CI.
"""

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHECKER = ROOT / "tools/check_scope.py"


def git(directory, *args):
    return subprocess.check_output(
        ["git", "-c", "core.autocrlf=false", "-c", "core.hooksPath=",
         "-c", "user.name=P0 rehearsal", "-c", "user.email=p0@example.invalid", *args],
        cwd=directory,
    )


def commit(repo, note):
    git(repo, "add", "-A")
    git(repo, "commit", "--quiet", "--no-gpg-sign", "-m", note)
    return git(repo, "rev-parse", "HEAD").decode().strip()


def check(repo, base):
    return subprocess.run(
        [sys.executable, str(CHECKER), "--task", "P0.1", "--base", base],
        cwd=repo, capture_output=True, text=True, encoding="utf-8",
    )


def snapshot(repo, sha, prefix):
    # Use Git blobs, never the surrounding workspace or local environment.
    listing = git(ROOT, "ls-tree", "-rz", "--full-name", sha, "--", ".")
    for entry in listing.split(b"\0"):
        if not entry:
            continue
        info, name = entry.split(b"\t", 1)
        mode, kind, oid = info.split()
        path = Path(name.decode()).relative_to(prefix)
        if kind != b"blob" or mode not in (b"100644", b"100755") or ".." in path.parts or path.is_absolute():
            raise ValueError("Unexpected checkout entry")
        dest = repo / path
        dest.parent.mkdir(exist_ok=True, parents=True)
        dest.write_bytes(git(ROOT, "cat-file", "blob", oid.decode()))


def project(base):
    if not re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", base):
        raise SystemExit("Expected the full baseline SHA")
    head = git(ROOT, "rev-parse", "HEAD").decode().strip()
    if git(ROOT, "status", "--porcelain", "--untracked-files=all"):
        raise SystemExit("Clean checkout required")
    git(ROOT, "merge-base", "--is-ancestor", base, head)
    prefix = git(ROOT, "rev-parse", "--show-prefix").decode().strip()
    changes = git(ROOT, "diff", "--no-renames", "--name-only", "-z", base, head).decode().split("\0")
    if any(path and not path.startswith(prefix) for path in changes):
        raise SystemExit("Out-of-project change")
    if git(ROOT, "show", f"{base}:{prefix}tools/check_scope.py") != git(ROOT, "show", "HEAD:./tools/check_scope.py"):
        raise SystemExit("Checker changed")
    with tempfile.TemporaryDirectory() as name:
        repo = Path(name)
        git(repo, "init", "-q", "-b", "local-p0")
        snapshot(repo, base, prefix)
        local_base = commit(repo, "projected baseline")
        # Initial P0 is append-only. Never silently keep a deleted file from the baseline.
        if git(ROOT, "diff", "--no-renames", "--diff-filter=D", "--name-only", base, head):
            raise SystemExit("Unexpected P0 deletion")
        snapshot(repo, head, prefix)
        candidate = commit(repo, "projected candidate")
        result = check(repo, local_base)
        if result.returncode:
            raise SystemExit(result.stderr)
        print(json.dumps(dict(base=base, head=head, local_base=local_base, projected=candidate,
                              result=result.stdout.strip(), paths=sorted(filter(None, changes)))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", required=True)
    project(parser.parse_args().base)
