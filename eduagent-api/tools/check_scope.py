"""EduAgent V2.2. Run at the repository root with Python 3.10+ and Git."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

# Hard upper bounds. A trusted per-task permit must narrow them to exact files.
REPO = "eduagent-api"
AREAS = {
    "P0.1": "foundation",
    "P1.1": "materials", "P1.2": "qa", "P1.3": "qa materials",
    "P2.1": "grading", "P2.2": "grading", "P2.3": "grading",
    "P3.1": "interview", "P3.2": "resume interview", "P3.3": "interview resume evidence",
    "P4.1": "learning_plan", "P4.2": "learning_plan", "P4.3": "learning_plan",
    "P4.4": "", "P4.5": "learning_plan",
    "P5.1": "tickets", "P5.2": "tickets", "P5.3": "tickets",
    "P6.1": "analytics", "P6.2": "analytics",
    "P7.1": "reports", "P7.2": "reports",
    "P8.1": "", "P8.2": "",
}
WORKERS = {"P2.1", "P2.2", "P2.3", "P4.1", "P4.3", "P7.2"}
PY_DEPS = {"P0.1", "P1.1", "P1.2", "P2.1", "P2.2", "P3.1", "P7.2"}
MIGRATIONS = {"P0.1", "P1.1", "P1.2", "P2.1", "P2.2", "P2.3", "P3.1",
              "P3.2", "P3.3", "P4.1", "P4.2", "P4.3", "P5.1", "P5.2", "P5.3", "P7.2"}
FROZEN = {"P1.3", "P4.4", "P4.5", "P8.1", "P8.2"}
REGULAR = (b"100644 ", b"100755 ")

def require(ok, message):
    if not ok:
        raise ValueError(message)

def git(*args):
    return subprocess.check_output(["git", *args])

def commit(value):
    require(re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", value), "full lowercase commit ID required")
    require(git("cat-file", "-t", value).strip() == b"commit", "commit required")
    return value

def names(*args):
    return {p.decode("utf-8") for p in git(*args).split(b"\0") if p}

def entry(rev, path):
    return git("ls-tree", "-z", rev, "--", ":(literal)" + path)

def scope(t, stage):
    prefixes = [f"tests/{stage}/", f"evals/{stage}/", f"docs/tasks/{t}/"]
    prefixes += [root + area + "/" for root in ("modules/", "apps/api/") for area in AREAS[t].split()]
    fixed = set()
    if t == "P0.1":
        prefixes += ["shared/foundation/", "infra/local/"]
        fixed.update((
            "README.md .gitignore .env.example apps/api/main.py apps/api/seed.py "
            "evals/gate.py alembic.ini migrations/env.py"
        ).split())
    if t == "P1.2":
        prefixes.append("shared/models/")
    if t == "P2.1":
        fixed.add("workers/main.py")
    if t in {"P0.1", "P1.2", "P2.1", "P7.2"}:
        fixed.add("compose.yaml")
    if t == "P4.4":
        prefixes.append("training/diagnosis/")
    if t == "P8.2":
        prefixes.append("docs/release/")
        fixed.add("README.md")
    if t not in FROZEN:
        fixed.update(("apps/api/routes.py", "contracts/openapi.json"))
        prefixes.append(f"contracts/examples/{stage}/")
    if t in WORKERS:
        prefixes.append(f"workers/{AREAS[t]}/")
        fixed.add("workers/registry.py")
    if t in PY_DEPS:
        fixed.update(("pyproject.toml", "uv.lock"))
    return tuple(prefixes), fixed

def check():
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", choices=AREAS, required=True)
    parser.add_argument("--base", required=True)
    parser.add_argument("--head")
    parser.add_argument("--permit", type=Path)
    args = parser.parse_args()
    require(git("rev-parse", "--show-prefix").strip() == b"", "run from repository root")
    t, base = args.task, commit(args.base)
    stage, sub = t.lower().split(".")
    head = commit(args.head) if args.head is not None else None
    if head:
        require(args.permit is not None, "CI needs a trusted permit")
        git("merge-base", "--is-ancestor", base, head)
    diff = ("diff", "--no-ext-diff", "--no-renames", "--ignore-submodules=none", "--name-only", "-z")
    paths = names(*diff, base, head, "--") if head else names(*diff, base, "--")
    if not head:
        paths |= names(*diff, "--cached", base, "--")
        paths |= names("ls-files", "--others", "--exclude-standard", "-z")
    allowed = None
    if args.permit:
        permit = json.loads(args.permit.read_text(encoding="utf-8"))
        require(permit["repo"] == REPO, "wrong repo")
        require(permit["task"] == t and permit["base"] == base, "wrong task or baseline")
        files = permit["files"]
        require(isinstance(files, list) and all(isinstance(p, str) for p in files), "invalid files")
        require(len(set(files)) == len(files), "duplicate file")
        allowed = set(files)
        require(paths <= allowed, f"outside permit: {sorted(paths - allowed)}")
    require(paths, "empty diff")
    prefixes, fixed = scope(t, stage)
    for p in sorted(paths | (allowed or set())):
        require(p.isprintable() and not any(c in p for c in "\\*?[]")
                and not {"", ".", ".."}.intersection(p.split("/")), f"bad path: {p!r}")
        old = entry(base, p)
        require(not old or old.startswith(REGULAR), f"non-regular baseline: {p}")
        if p.startswith("migrations/") and p not in fixed:
            pattern = rf"migrations/{stage}/{stage}_{sub}_[a-z0-9_]+\.(sql|py)"
            require(t in MIGRATIONS and re.fullmatch(pattern, p), f"wrong migration: {p}")
            require(not old, f"old migration: {p}")
        else:
            require(p in fixed or p.startswith(prefixes), f"outside task: {p}")
        if p not in paths:
            continue
        if head:
            new = entry(head, p)
            require(not new or new.startswith(REGULAR), f"non-regular file: {p}")
        else:
            path = Path(p)
            require(not path.is_symlink() and (not path.exists() or path.is_file()), f"non-regular file: {p}")
            new = path.is_file()
        if p == "contracts/openapi.json":
            require(new, "cannot remove the OpenAPI source")
    print("PATH_CHECK_OK" if head else "LOCAL_PRECHECK_ONLY", t, len(paths))

if __name__ == "__main__":
    try:
        check()
    except (ValueError, KeyError, TypeError, OSError, subprocess.CalledProcessError) as error:
        print("BLOCKED", error, file=sys.stderr)
        sys.exit(2)
