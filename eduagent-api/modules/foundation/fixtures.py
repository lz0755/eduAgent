"""Synthetic, non-personal identities and deliberately colliding course identifiers."""

from datetime import UTC, date, datetime

from sqlalchemy import text

VERSION = "p0-demo-1"
VERSIONS = {"demo": VERSION, "joint": "p0-joint-1"}
START = datetime(2025, 1, 1, tzinfo=UTC)
COLUMNS = {
    "tenant": "tenant_id, name, fixture_version",
    "account": "tenant_id, account_id, demo_account",
    "course": "tenant_id, course_id, name, timezone, term_start",
    "classroom": "tenant_id, class_id, course_id, name",
    "membership": "tenant_id, class_id, account_id, role, permission_revision, valid_from, valid_until",
    "topic": "tenant_id, course_id, topic_id, class_id, title, required",
    "topic_dependency": "tenant_id, course_id, class_id, topic_id, prerequisite",
}
CLASSES = [
    ("A", "db", "a1", "甲", "A1"),
    ("A", "db", "a2", "乙", "A2"),
    ("B", "db", "a1", "甲", "B1"),
    ("B", "other", "b1", "乙", "B2"),
]
# A student can only see the classes explicitly listed here.
PEOPLE = [
    ("A", "learner-a", "learner", ["a1"]),
    ("A", "peer-a", "learner", ["a1"]),
    ("A", "learner-a2", "learner", ["a2"]),
    ("A", "switch-a", "learner", ["a1", "a2"]),
    ("A", "teacher-a", "teacher", ["a1"]),
    ("A", "teacher-a2", "teacher", ["a2"]),
    ("A", "unassigned", "teacher", []),
    ("A", "former", "learner", ["a1"]),
    ("B", "learner-b", "learner", ["a1"]),
    ("B", "teacher-b", "teacher", ["a1"]),
    ("B", "learner-b2", "learner", ["b1"]),
    ("B", "teacher-b2", "teacher", ["b1"]),
]


def data(profile="demo"):
    version = VERSIONS[profile]
    people = PEOPLE
    if profile == "joint":
        people = [*PEOPLE, ("A", "switch-teacher-a", "teacher", ["a1", "a2"])]
    return {
        "tenant": [(t, f"演示 {t}", version) for t in ("A", "B")],
        "account": [(t, name, name) for t, name, _, _ in people],
        "course": [(t, c, "数据库", "Asia/Shanghai", date(2026, 9, 1))
                   for t, c in [("A", "db"), ("B", "db"), ("B", "other")]],
        "classroom": [(t, k, c, label + "班") for t, c, k, label, _ in CLASSES],
        "membership": [
            (t, k, name, role, 1, START,
             datetime(2025, 2, 1, tzinfo=UTC) if name == "former" else None)
            for t, name, role, classes in people for k in classes
        ],
        "topic": [
            (t, c, f"{k}-{n}", k, f"{title} {marker}", True)
            for t, c, k, _, marker in CLASSES
            for n, title in [(1, "事务"), (2, "隔离")]
        ],
        "topic_dependency": [(t, c, k, f"{k}-2", f"{k}-1") for t, c, k, *_ in CLASSES],
    }


def populate(db, *, profile="demo"):
    rows = data(profile)
    tables = set(db.scalars(text("SELECT tablename FROM pg_tables WHERE schemaname='public'")))
    if tables != set(rows) | {"session", "audit_event", "alembic_version"}:
        raise RuntimeError("Unrecognized demo schema")
    db.execute(text("LOCK TABLE tenant IN SHARE ROW EXCLUSIVE MODE"))
    existing = {table: set(db.execute(text(f"SELECT {COLUMNS[table]} FROM {table}"))) for table in rows}
    if any(existing.values()):
        if any(existing[name] != set(values) for name, values in rows.items()):
            raise RuntimeError("Nonempty or changed sample data, refusing to reseed")
        return "unchanged"
    if db.scalar(text("SELECT EXISTS(SELECT 1 FROM audit_event) OR EXISTS(SELECT 1 FROM session)")):
        raise RuntimeError("Unknown database history")
    for table, values in rows.items():
        placeholders = ", ".join(["%s"] * len(values[0]))
        db.exec_driver_sql(f"INSERT INTO {table} ({COLUMNS[table]}) VALUES ({placeholders})", values)
    return "initialized"
