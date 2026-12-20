"""Local measurements only. Do not sign a gate from the business branch."""

import argparse
import hashlib
import json
import os
import platform
import re
import subprocess
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

import pytest
from sqlalchemy import text

from modules.foundation.fixtures import VERSION, VERSIONS
from shared.foundation.database import check_database

STAGES = {"P0": "tests/p0"}


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", required=True, choices=STAGES)
    parser.add_argument("--profile", required=True, choices=["offline"])
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    if out.parent != Path("artifacts", args.stage).resolve() or out.exists():
        parser.error("Choose a fresh artifacts/<stage>/<run-id>")
    base = os.getenv("BASE_SHA", "")
    if not re.fullmatch(r"(?:[a-f0-9]{40}|[a-f0-9]{64})", base):
        parser.error("BASE_SHA must be a full commit")
    if os.getenv("APP_ENV") != "demo" or not os.getenv("DATABASE_URL"):
        parser.error("Set APP_ENV=demo and the local DATABASE_URL")
    git("merge-base", "--is-ancestor", base, "HEAD")
    if git("status", "--porcelain", "--untracked-files=all"):
        parser.error("Commit or isolate the candidate first")
    from apps.api.main import app
    from infra.local.export import SOURCE, schema_bytes

    if SOURCE.read_bytes() != schema_bytes(app):
        parser.error("The contract bytes differ from the application")
    with app.state.engine.connect() as db:
        check_database(db, app.state.settings, app.state.head)
        postgres = db.scalar(text("SHOW server_version"))
    out.mkdir(parents=True, exist_ok=False)
    manifest = dict(
        stage=args.stage, task="P0.1", profile=args.profile, run_id=out.name,
        be_sha=git("rev-parse", "HEAD"), base_sha=base,
        contract_version=app.version, schema_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        started_at=datetime.now(UTC).isoformat(), python=platform.python_version(), postgres=postgres,
        migration=app.state.head, fixture=VERSION, fixtures=VERSIONS,
        environment="isolated demo + temporary test databases",
        dependencies={p: version(p) for p in (
            "fastapi", "sqlalchemy", "psycopg", "alembic", "uvicorn", "pytest",
            "pydantic", "starlette", "httpx", "jsonschema",
        )},
        substitutes=[], workers=0,
    )
    write(out / "manifest.json", manifest)
    from evals.p0.evidence import Evidence
    evidence = Evidence()
    code = pytest.main(["-q", "--disable-plugin-autoload", "--tb=no", STAGES[args.stage]],
                       plugins=[evidence])
    results = evidence.report(code)
    (out / "cases.jsonl").write_text(evidence.jsonl(), encoding="utf-8")
    if git("rev-parse", "HEAD") != manifest["be_sha"] or git("status", "--porcelain", "--untracked-files=all"):
        results.update(recommendation="BLOCKED", checkout_changed=True)
    results["finished_at"] = datetime.now(UTC).isoformat()
    write(out / "results.json", results)
    (out / "review.md").write_text(
        f"# {args.stage} / {out.name}\n\n"
        f"本地建议为 {results['recommendation']}。复跑时替换运行号。\n\n"
        f"    uv run --frozen python -m evals.gate --stage {args.stage} --profile offline "
        f"--out artifacts/{args.stage}/<new-id>\n\n"
        "基线与候选见 manifest.json，逐例实测见 cases.jsonl，失败和缺测见 results.json。"
        "人工复核与回退见 docs/tasks/P0.1/milestone/review.md。未签发任何联合门禁。\n",
        encoding="utf-8",
    )
    return 0 if results["recommendation"] == "REVIEW" else 1


if __name__ == "__main__":
    raise SystemExit(main())
