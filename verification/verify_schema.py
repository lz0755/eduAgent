import hashlib, json, os
from pathlib import Path

p = Path("contracts/openapi.json")
blob = p.read_bytes()
doc = json.loads(blob)
want = {k: os.environ[k.upper()] for k in ("contract_version", "schema_sha256")}
if not str(doc.get("openapi", "")).startswith("3.1.") or not doc.get("paths"):
    raise SystemExit("invalid or empty schema")
if hashlib.sha256(blob).hexdigest() != want["schema_sha256"]:
    raise SystemExit("artifact mismatch")
repo = os.environ["REPO"]
if repo == "eduagent-web":
    lock = json.loads(Path("contracts/contract.lock.json").read_text(encoding="utf-8"))
    if any(lock.get(k) != v for k, v in want.items()):
        raise SystemExit("lock mismatch")
elif repo != "eduagent-api":
    raise SystemExit("unknown repository")
print("SCHEMA_BYTES_OK")
