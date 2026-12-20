"""EduAgent V2.2. Run at the repository root with Python 3.10+ and Git."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

# Hard upper bounds. A trusted per-task permit must narrow them to exact files.
REPO = "eduagent-web"
AREAS = {
    "P0.1": "",
    "P1.1": "materials", "P1.2": "qa", "P1.3": "qa materials",
    "P2.1": "grading", "P2.2": "grading", "P2.3": "grading",
    "P3.1": "interview", "P3.2": "resume interview", "P3.3": "interview",
    "P4.1": "learning_plan", "P4.2": "learning_plan", "P4.3": "learning_plan",
    "P4.4": "", "P4.5": "learning_plan",
    "P5.1": "tickets", "P5.2": "tickets", "P5.3": "tickets",
    "P6.1": "analytics", "P6.2": "analytics",
    "P7.1": "reports", "P7.2": "reports",
    "P8.1": "", "P8.2": "",
}
ROUTES = {"P0.1", "P1.1", "P1.2", "P2.1", "P2.2", "P3.1", "P3.2",
          "P4.1", "P4.3", "P5.1", "P6.1", "P7.1"}
REFUSAL = "src/modules/qa/components/RefusalActions.vue"
MIRROR = {"contracts/openapi.json", "contracts/contract.lock.json"}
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
    if t == "P4.4":
        return (), set()
    prefixes = [f"docs/tasks/{t}/"]
    prefixes += [f"tests/{kind}/{stage}/" for kind in ("unit", "e2e", "contract")]
    prefixes += [f"src/modules/{area}/" for area in AREAS[t].split()]
    fixed = set()
    if stage != "p8":
        prefixes.append(f"mocks/{stage}/")
    if t == "P0.1":
        prefixes.append("src/shell/")
        fixed.update((
            "README.md .gitignore .env.example index.html src/main.ts src/App.vue "
            "src/vite-env.d.ts tsconfig.json tsconfig.app.json tsconfig.node.json "
            "vite.config.ts vitest.config.ts playwright.config.ts"
        ).split())
    if t in ROUTES:
        fixed.add("src/routes.ts")
    if t in {"P0.1", "P6.1"}:
        fixed.update(("package.json", "package-lock.json"))
    if t not in FROZEN:
        fixed.update(MIRROR)
    if t == "P5.1":
        fixed.add(REFUSAL)
    if t == "P8.2":
        prefixes.append("docs/release/")
        fixed.add("README.md")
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
    if t == "P4.4":
        require(head == base and allowed == set() and not paths, "P4.4 needs base=head and files=[]")
        require(git("rev-parse", "HEAD").strip().decode() == base, "check out the frozen revision")
        require(not git("status", "--porcelain", "--untracked-files=all"), "dirty P4.4 checkout")
        print("NO_CHANGE", t, 0)
        return
    require(paths, "empty diff")
    require(not paths & MIRROR or MIRROR <= paths, "refresh OpenAPI and its lock together")
    prefixes, fixed = scope(t, stage)
    for p in sorted(paths | (allowed or set())):
        require(p.isprintable() and not any(c in p for c in "\\*?[]")
                and not {"", ".", ".."}.intersection(p.split("/")), f"bad path: {p!r}")
        old = entry(base, p)
        require(not old or old.startswith(REGULAR), f"non-regular baseline: {p}")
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
        if p in MIRROR:
            require(new, "cannot remove contract files")
        if t == "P5.1" and p == REFUSAL:
            require(old and new, "P5.1 may only edit the existing refusal action")
    print("PATH_CHECK_OK" if head else "LOCAL_PRECHECK_ONLY", t, len(paths))

if __name__ == "__main__":
    try:
        check()
    except (ValueError, KeyError, TypeError, OSError, subprocess.CalledProcessError) as error:
        print("BLOCKED", error, file=sys.stderr)
        sys.exit(2)
