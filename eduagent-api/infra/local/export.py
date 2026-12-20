"""Export exactly the configured demo API and compare its raw UTF-8 bytes."""

import argparse
import hashlib
import json
from pathlib import Path

from apps.api.main import app

SOURCE = Path("contracts/openapi.json")


def schema_bytes(service):
    return json.dumps(service.openapi(), ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true", help="Create a new candidate, never overwrite")
    args = parser.parse_args()
    if not app.state.settings.demo:
        parser.error("Select the demo profile for contract verification")
    data = schema_bytes(app)
    if args.write:
        SOURCE.parent.mkdir(parents=True, exist_ok=True)
        with SOURCE.open("xb") as output:
            output.write(data)
    if SOURCE.read_bytes() != data:
        raise SystemExit("Contract differs from application")
    print(json.dumps({"contract_version": app.version, "schema_sha256": hashlib.sha256(data).hexdigest()}))


if __name__ == "__main__":
    main()
