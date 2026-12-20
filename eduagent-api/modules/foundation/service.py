"""Foundation use cases. Every invocation is scoped to one request and transaction."""

import hashlib
import re
import secrets
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.engine import Connection


class Denied(Exception):
    def __init__(self, status, code, reason=None):
        self.status = status
        self.code = code
        self.reason = reason or code


def digest(token):
    return hashlib.sha256(token.encode()).digest()


def csrf(token):
    return hashlib.sha256(b"csrf\0" + token.encode()).hexdigest()


@dataclass
class Access:
    db: Connection
    token: str | None
    tenant_id: str | None = None
    account_id: str | None = None
    object_ref: str = "session"
    outcome: str = "OK"

    def audit(self, trace, action, denial=None):
        self.db.execute(text("""
            INSERT INTO audit_event (tenant_id,actor_id,action,object_ref,decision,reason_code,trace_id)
            VALUES (:tenant,:actor,:action,:object,:decision,:reason,:trace)
        """), dict(tenant=self.tenant_id, actor=self.account_id, action=action,
                   object=self.object_ref, decision="deny" if denial else "allow",
                   reason=denial.reason if denial else self.outcome, trace=trace))

    def login(self, demo_account, origins, settings):
        if not settings.demo or origins != [settings.origin]:
            raise Denied(403, "ORIGIN_DENIED")
        row = self.db.execute(text("""
            SELECT tenant_id, account_id FROM account WHERE demo_account=:account
        """), {"account": demo_account}).one_or_none()
        if row is None:
            raise Denied(401, "INVALID_ACCOUNT")
        self.tenant_id, self.account_id = row
        if self.token:
            previous = self._revoke()
            if previous:
                self.outcome = "SESSION_ROTATED"
                self.object_ref = "previous-actor/" + digest("\0".join(previous)).hex()[:24]
        token = secrets.token_urlsafe(32)
        self.db.execute(text("""
            INSERT INTO session (digest,tenant_id,account_id,expires_at)
            VALUES (:digest,:tenant,:account,now()+make_interval(secs => :ttl))
        """), dict(digest=digest(token), tenant=self.tenant_id, account=self.account_id, ttl=settings.lifetime))
        return token

    def authenticate(self, *, exclusive=False):
        if not self.token or not re.fullmatch(r"[\w-]{43}", self.token, re.ASCII):
            raise Denied(401, "INVALID_SESSION", "MISSING_OR_MALFORMED_SESSION")
        lock = "FOR UPDATE" if exclusive else "FOR SHARE"
        row = self.db.execute(text(f"""
            SELECT tenant_id, account_id, revoked_at, expires_at
            FROM session WHERE digest=:digest {lock}
        """), {"digest": digest(self.token)}).one_or_none()
        if row is None:
            raise Denied(401, "INVALID_SESSION", "SESSION_UNKNOWN")
        self.tenant_id, self.account_id = row.tenant_id, row.account_id
        if row.revoked_at:
            raise Denied(401, "INVALID_SESSION", "SESSION_REVOKED")
        self._session_time(row.expires_at)
        return row.expires_at

    def _session_time(self, expires_at):
        now = self.db.scalar(text("SELECT clock_timestamp()"))
        if expires_at <= now:
            raise Denied(401, "INVALID_SESSION", "SESSION_EXPIRED")
        return now

    def _revoke(self):
        return self.db.execute(text("""
            UPDATE session SET revoked_at=clock_timestamp()
            WHERE digest=:digest AND revoked_at IS NULL
            RETURNING tenant_id, account_id
        """), {"digest": digest(self.token)}).one_or_none()

    def logout(self, tokens):
        self.authenticate(exclusive=True)
        if len(tokens) != 1 or not secrets.compare_digest(tokens[0].encode(), csrf(self.token).encode()):
            raise Denied(403, "CSRF_DENIED")
        self._revoke()

    def _memberships(self, course_id=None, class_id=None):
        expires_at = self.authenticate()
        rows = self.db.execute(text("""
            SELECT course_id, class_id, role, permission_revision,
                   c.name AS course_name, k.name AS class_name, valid_from, valid_until
            FROM membership m
            JOIN classroom k USING (tenant_id, class_id)
            JOIN course c USING (tenant_id, course_id)
            WHERE tenant_id=:tenant AND account_id=:account
              AND (:all_classes OR (course_id=:course AND class_id=:classroom))
              AND tstzrange(valid_from,valid_until,'[)') @> statement_timestamp()
            ORDER BY course_id, class_id FOR SHARE OF m, k
        """), dict(tenant=self.tenant_id, account=self.account_id, all_classes=course_id is None,
                   course=course_id, classroom=class_id)).all()
        # A revocation may have committed while FOR SHARE waited. Authorize all rows
        # at one database instant after acquiring the locks, including session expiry.
        now = self._session_time(expires_at)
        return [
            dict(course_id=row.course_id, class_id=row.class_id, role=row.role,
                 permission_revision=row.permission_revision, course_name=row.course_name,
                 class_name=row.class_name)
            for row in rows if row.valid_from <= now and (row.valid_until is None or now < row.valid_until)
        ]

    def me(self):
        memberships = self._memberships()
        return dict(account_id=self.account_id, memberships=memberships, csrf_token=csrf(self.token))

    def topics(self, course_id, class_id):
        memberships = self._memberships(course_id, class_id)
        # Do not store arbitrary user-supplied resource strings in the audit trail.
        self.object_ref = "course/" + digest(course_id + "\0" + class_id).hex()[:24]
        args = dict(tenant=self.tenant_id, account=self.account_id, course=course_id, classroom=class_id)
        if not memberships:
            # Audit only inside the session tenant. Never probe another tenant's resources.
            reason = self.db.scalar(text("""
                SELECT CASE WHEN count(m.account_id) = 0 THEN 'NOT_CLASS_MEMBER'
                            WHEN max(m.valid_from) > statement_timestamp() THEN 'MEMBERSHIP_PENDING'
                            ELSE 'MEMBERSHIP_ENDED' END
                FROM classroom k
                LEFT JOIN membership m ON (m.tenant_id,m.class_id)=(k.tenant_id,k.class_id)
                     AND m.account_id=:account
                WHERE k.tenant_id=:tenant AND k.class_id=:classroom AND k.course_id=:course
                GROUP BY k.class_id
            """), args)
            raise Denied(404, "NOT_FOUND", reason or "TARGET_NOT_IN_TENANT")
        self.object_ref += f"/r{memberships[0]['permission_revision']}"
        topics = self.db.execute(text("""
            SELECT topic_id, title, required,
                ARRAY(SELECT d.prerequisite FROM topic_dependency d
                      WHERE d.tenant_id=t.tenant_id AND d.course_id=t.course_id
                        AND d.class_id=t.class_id AND d.topic_id=t.topic_id
                      ORDER BY d.prerequisite) AS prerequisites
            FROM topic t
            WHERE tenant_id=:tenant AND course_id=:course AND class_id=:classroom
            ORDER BY topic_id
        """), args).mappings().all()
        return dict(course_id=course_id, class_id=class_id, topics=topics)
