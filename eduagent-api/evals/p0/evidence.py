"""Record observations produced by the tests, without copying exceptions or credentials."""

import json
from collections import Counter

REQUIRED = {
    "B0-01": {"rebuild", "guard", "constraints", "restart", "contract", "health", "unmanaged", "configuration"},
    "B0-02": {"class-replay", "login", "matrix", "paired-classes"},
    "B0-03": {"csrf", "revision", "expiry", "ambiguous", "actor", "waiting-reader", "audit-rollback"},
    "B0-04": {"negative"},
}


class Evidence:
    def __init__(self):
        self.cases = {}
        self.invalid = []

    def pytest_collection_finish(self, session):
        seen = set()
        for item in session.items:
            marker = item.get_closest_marker("case")
            if not marker:
                self.invalid.append(item.nodeid)
                continue
            group, sample, expected = marker.args
            if sample not in REQUIRED.get(group, set()) or (group, sample) in seen:
                self.invalid.append(item.nodeid)
                continue
            seen.add((group, sample))
            self.cases[item.nodeid] = dict(
                case_id=group, sample_id=sample, expected=expected, actual={}, profile="offline",
                trace_id=None, status="NOT_RUN", failure_reason=None, evidence=[item.nodeid],
            )

    def pytest_runtest_logreport(self, report):
        row = self.cases.get(report.nodeid)
        if not row:
            return
        if report.failed or report.skipped:
            row.update(status="FAIL" if report.failed else "BLOCKED",
                       failure_reason=f"{report.when}: {report.outcome}")
        elif report.when == "call" and report.passed:
            row["status"] = "PASS"

    def pytest_runtest_teardown(self, item):
        row = self.cases.get(item.nodeid)
        if row:
            actual = item.observations
            row["actual"] = actual
            traces = actual.get("traces", []) or [entry["trace_id"] for entry in actual.get("http", [])]
            row["trace_id"] = traces[-1] if traces else None

    def report(self, exit_code):
        rows = list(self.cases.values())
        for row in rows:
            if not row["actual"] and row["status"] == "PASS":
                row.update(status="BLOCKED", failure_reason="missing observation")
        required = {f"{group}/{name}" for group, names in REQUIRED.items() for name in names}
        seen = {f"{r['case_id']}/{r['sample_id']}" for r in rows}
        failed = [r["sample_id"] for r in rows if r["status"] == "FAIL"]
        passed = Counter(r["case_id"] for r in rows if r["status"] == "PASS")
        missing = sorted(required - seen)
        complete = not (exit_code or self.invalid or missing) and passed.total() == len(required)
        return dict(
            samples=len(rows), denominator=len(required), passed=passed.total(),
            groups={group: {"passed": passed[group], "expected": len(samples)}
                    for group, samples in REQUIRED.items()},
            failed=failed, missing=missing, invalid=self.invalid, pytest_exit=int(exit_code),
            unexecuted=[r["sample_id"] for r in rows if r["status"] in {"NOT_RUN", "BLOCKED"}],
            recommendation="REVIEW" if complete else "FAIL" if failed else "BLOCKED",
            pending=["protected scope", "F0-01", "J0-01", "G0"], veto_review="manual",
        )

    def jsonl(self):
        return "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in self.cases.values())
