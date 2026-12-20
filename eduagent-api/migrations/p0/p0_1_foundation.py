"""P0.1. Empty baseline, no backfill. Preserve data on application rollback."""

from alembic import op

revision = "p0_1_foundation"
down_revision = None


def upgrade():
    op.execute("""
        CREATE EXTENSION IF NOT EXISTS btree_gist;
        CREATE TABLE tenant (
            tenant_id text PRIMARY KEY,
            name text NOT NULL,
            fixture_version text
        );
        CREATE TABLE account (
            tenant_id text REFERENCES tenant NOT NULL,
            account_id text NOT NULL,
            demo_account text UNIQUE NOT NULL,
            PRIMARY KEY (tenant_id, account_id)
        );
        CREATE TABLE session (
            digest bytea PRIMARY KEY,
            tenant_id text NOT NULL,
            account_id text NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            expires_at timestamptz NOT NULL,
            revoked_at timestamptz,
            FOREIGN KEY (tenant_id, account_id) REFERENCES account
        );
        CREATE TABLE course (
            tenant_id text REFERENCES tenant NOT NULL,
            course_id text NOT NULL,
            name text NOT NULL,
            timezone text NOT NULL,
            term_start date NOT NULL,
            PRIMARY KEY (tenant_id, course_id)
        );
        CREATE TABLE classroom (
            tenant_id text NOT NULL,
            class_id text NOT NULL,
            course_id text NOT NULL,
            name text NOT NULL,
            PRIMARY KEY (tenant_id, class_id),
            UNIQUE (tenant_id, course_id, class_id),
            FOREIGN KEY (tenant_id, course_id) REFERENCES course
        );
        CREATE TABLE membership (
            tenant_id text NOT NULL,
            class_id text NOT NULL,
            account_id text NOT NULL,
            role text NOT NULL CHECK (role IN ('learner', 'teacher')),
            permission_revision integer NOT NULL CHECK (permission_revision > 0),
            valid_from timestamptz NOT NULL,
            valid_until timestamptz,
            PRIMARY KEY (tenant_id, class_id, account_id, valid_from),
            FOREIGN KEY (tenant_id, class_id) REFERENCES classroom,
            FOREIGN KEY (tenant_id, account_id) REFERENCES account,
            CHECK (valid_until IS NULL OR valid_until > valid_from),
            EXCLUDE USING gist (
                tenant_id WITH =, class_id WITH =, account_id WITH =,
                tstzrange(valid_from, valid_until, '[)') WITH &&
            )
        );
        CREATE TABLE topic (
            tenant_id text NOT NULL,
            course_id text NOT NULL,
            topic_id text NOT NULL,
            class_id text NOT NULL,
            title text NOT NULL,
            required boolean NOT NULL,
            PRIMARY KEY (tenant_id, course_id, topic_id),
            UNIQUE (tenant_id, course_id, class_id, topic_id),
            FOREIGN KEY (tenant_id, course_id, class_id) REFERENCES classroom (tenant_id, course_id, class_id)
        );
        CREATE TABLE topic_dependency (
            tenant_id text NOT NULL,
            course_id text NOT NULL,
            class_id text NOT NULL,
            topic_id text NOT NULL,
            prerequisite text NOT NULL,
            PRIMARY KEY (tenant_id, course_id, topic_id, prerequisite),
            FOREIGN KEY (tenant_id, course_id, class_id, topic_id)
                REFERENCES topic (tenant_id, course_id, class_id, topic_id),
            FOREIGN KEY (tenant_id, course_id, class_id, prerequisite)
                REFERENCES topic (tenant_id, course_id, class_id, topic_id),
            CHECK (topic_id <> prerequisite)
        );
        CREATE TABLE audit_event (
            event_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
            tenant_id text,
            actor_id text,
            action text NOT NULL,
            object_ref text NOT NULL,
            decision text NOT NULL CHECK (decision IN ('allow', 'deny')),
            reason_code text NOT NULL,
            trace_id text UNIQUE NOT NULL,
            occurred_at timestamptz NOT NULL DEFAULT clock_timestamp()
        );
    """)
    op.execute("""
        CREATE FUNCTION enforce_dag() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            -- Serialize concurrent changes to a course, including repeatable-read writers.
            UPDATE course SET name = name
            WHERE tenant_id = NEW.tenant_id AND course_id = NEW.course_id;
            IF EXISTS (
                WITH RECURSIVE ancestors(id) AS (
                    SELECT NEW.prerequisite
                    UNION
                    SELECT d.prerequisite FROM topic_dependency d JOIN ancestors a ON a.id=d.topic_id
                    WHERE d.tenant_id=NEW.tenant_id AND d.course_id=NEW.course_id
                )
                SELECT 1 FROM ancestors WHERE id=NEW.topic_id
            ) THEN
                RAISE EXCEPTION 'topic dependency cycle' USING ERRCODE='23514';
            END IF;
            RETURN NULL;
        END $$;
        CREATE TRIGGER validate_graph AFTER INSERT OR UPDATE ON topic_dependency
            FOR EACH ROW EXECUTE FUNCTION enforce_dag();
        CREATE FUNCTION prevent_audit_change() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'append only' USING ERRCODE='23514';
        END $$;
        CREATE TRIGGER preserve_audit BEFORE UPDATE OR DELETE OR TRUNCATE ON audit_event
            FOR EACH STATEMENT EXECUTE FUNCTION prevent_audit_change();
    """)


def downgrade():
    raise RuntimeError("P0.1 has no earlier schema. Retain this database for inspection.")
