"""Separate Platform Ops authorization and read-only Workspace diagnostics."""

import hashlib
import re

from alembic import op

revision = "0053"
down_revision = "0052"
branch_labels = None
depends_on = None

PREVIOUS_NONFUNCTION = "18790fe9d6a425be6ca8fdcc3a3c42ecdbd7040e730e14c9e2480685bf759110"
NONFUNCTION = "d4e2f35799e8a588d6430986953b038b1d74987a1b87912d8cc4319e2e0cd17f"

PROFILE = "platform.platform_ops_health_schema_profile()"
REQUIRE_SESSION = "platform.ops_require_session(text)"
SESSION = "platform.ops_session(text)"
LOGIN = "platform.ops_login(text,uuid,bigint,bigint,text,integer)"
WORKSPACES = "platform.ops_workspaces(text,text,uuid)"
HEALTH = "platform.ops_workspace_health(text,uuid)"
RUNTIME_FUNCTIONS = (SESSION, LOGIN, WORKSPACES, HEALTH)

DEFINITIONS = {
    REQUIRE_SESSION: """CREATE FUNCTION platform.ops_require_session(p_hash text)
      RETURNS platform.auth_sessions LANGUAGE plpgsql SECURITY DEFINER
      SET search_path=pg_catalog,pg_temp AS $$
      DECLARE locked platform.auth_sessions%ROWTYPE;
      BEGIN
        locked := platform.auth_lock_session(p_hash, false);
        IF locked.user_account_id IS NULL THEN
          RAISE EXCEPTION 'SESSION_REQUIRED' USING ERRCODE='P3201';
        END IF;
        IF locked.purpose <> 'PLATFORM_OPS' THEN
          RAISE EXCEPTION 'ACCESS_DENIED' USING ERRCODE='P3201';
        END IF;
        PERFORM 1 FROM platform.platform_role_assignments r
          WHERE r.user_account_id=locked.user_account_id AND r.role='PLATFORM_OPERATOR'
            AND r.revoked_at IS NULL AND r.granted_at<=locked.created_at FOR SHARE;
        IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED' USING ERRCODE='P3201'; END IF;
        RETURN locked;
      END $$""",
    SESSION: """CREATE FUNCTION platform.ops_session(p_hash text)
      RETURNS timestamptz LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      SELECT (platform.ops_require_session(p_hash)).expires_at
      $$""",
    LOGIN: """CREATE FUNCTION platform.ops_login(
      p_previous text,p_account uuid,p_account_version bigint,p_credential_version bigint,
      p_new text,p_ttl integer)
      RETURNS timestamptz LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      DECLARE expiry timestamptz;
      BEGIN
        PERFORM 1 FROM platform.user_accounts WHERE id=p_account AND status='ACTIVE' FOR SHARE;
        IF NOT FOUND THEN RETURN NULL; END IF;
        PERFORM 1 FROM platform.platform_role_assignments
          WHERE user_account_id=p_account AND role='PLATFORM_OPERATOR'
            AND revoked_at IS NULL AND granted_at<=clock_timestamp() FOR SHARE;
        IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED' USING ERRCODE='P3201'; END IF;
        expiry := platform.auth_login(
          p_previous,p_account,p_account_version,p_credential_version,p_new,p_ttl);
        IF expiry IS NOT NULL THEN
          UPDATE platform.auth_sessions SET purpose='PLATFORM_OPS' WHERE token_hash=p_new;
        END IF;
        RETURN expiry;
      END $$""",
    WORKSPACES: """CREATE FUNCTION platform.ops_workspaces(p_hash text,p_search text,p_after uuid)
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      BEGIN
        PERFORM platform.ops_require_session(p_hash);
        IF p_search IS NULL OR char_length(p_search)>80 THEN
          RAISE EXCEPTION 'INVALID_REQUEST' USING ERRCODE='P3201';
        END IF;
        RETURN (
          SELECT coalesce(jsonb_agg(jsonb_build_object(
            'id',matches.id,'label',matches.label,'status',matches.status,
            'has_dead_jobs',EXISTS(
              SELECT 1 FROM platform.messaging_jobs jobs
              WHERE jobs.workspace_id=matches.id AND jobs.status='DEAD'
            )
          ) ORDER BY matches.id),'[]'::jsonb)
          FROM (
            SELECT id,status,coalesce(ops_label,'Workspace '||upper(right(id::text,12))) AS label
            FROM platform.workspaces
            WHERE (p_after IS NULL OR id>p_after)
              AND (strpos(lower(coalesce(ops_label,'Workspace '||right(id::text,12))),
                       lower(p_search))>0 OR strpos(id::text,lower(p_search))>0)
            ORDER BY id LIMIT 51
          ) matches
        );
      END $$""",
    HEALTH: """CREATE FUNCTION platform.ops_workspace_health(p_hash text,p_workspace uuid)
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      DECLARE moment timestamptz;
        result jsonb;
      BEGIN
        PERFORM platform.ops_require_session(p_hash);
        moment := clock_timestamp();
        WITH workspace AS (
          SELECT id,status,coalesce(ops_label,'Workspace '||upper(right(id::text,12))) AS label
          FROM platform.workspaces WHERE id=p_workspace
        ), waiting AS (
          SELECT 'inbox' AS queue,count(*) AS depth,min(received_at) AS oldest
          FROM platform.inbox_events WHERE workspace_id=p_workspace AND status='PENDING'
          UNION ALL
          SELECT 'outbox',count(*),min(created_at)
          FROM app.outbox_events WHERE workspace_id=p_workspace AND status='PENDING'
        ), queues AS (
          SELECT jsonb_object_agg(queue,jsonb_build_object(
            'depth',depth,'oldest_pending_at',oldest,
            'oldest_age_seconds',CASE WHEN oldest IS NOT NULL
              THEN greatest(0,floor(extract(epoch FROM moment-oldest)))::bigint END
          )) AS data FROM waiting
        ), telegram AS (
          SELECT c.id,s.observed_at,
            CASE WHEN c.status<>'ACTIVE' THEN 'DISABLED'
              WHEN s.observed_at IS NULL THEN 'UNOBSERVED'
              WHEN s.observed_generation<>s.generation
                OR s.observed_at<=moment-interval '30 seconds' THEN 'STALE'
              WHEN s.error_code IS NOT NULL THEN 'UNAVAILABLE'
              WHEN s.is_enabled IS NOT TRUE THEN 'DISABLED'
              WHEN s.can_reply IS NOT TRUE THEN 'RIGHTS_MISSING'
              ELSE 'AVAILABLE' END AS state,
            CASE WHEN s.error_code IN ('DEPENDENCY_TIMEOUT','DEPENDENCY_UNAVAILABLE',
              'NOT_ALLOWED','INVALID_INPUT') THEN s.error_code END AS reason_code
          FROM app.channel_connections c
          LEFT JOIN platform.telegram_connection_state s
            ON (s.workspace_id,s.connection_id)=(c.workspace_id,c.id)
          WHERE c.workspace_id=p_workspace AND c.provider='TELEGRAM'
        ), job_faults AS (
          SELECT id,kind,correlation_id,status,
            CASE WHEN status='DEAD' THEN completed_at ELSE lease_until END AS occurred_at,
            CASE WHEN status='RUNNING' THEN 'LEASE_EXPIRED'
              WHEN error_code IN ('NOT_ALLOWED','RETRY_EXHAUSTED','DEPENDENCY_TIMEOUT',
                'DEPENDENCY_UNAVAILABLE','UNKNOWN_EXTERNAL_RESULT','INVALID_INPUT',
                'MESSAGE_ID_CONFLICT','CONVERSATION_IDENTITY_CONFLICT','CONTEXT_INPUT_PENDING')
                THEN error_code ELSE 'UNKNOWN_REASON' END AS reason_code
          FROM platform.messaging_jobs
          WHERE workspace_id=p_workspace AND (status='DEAD' OR (status='RUNNING' AND lease_until<=moment))
        ), jobs AS (
          SELECT jsonb_object_agg(group_name,jsonb_build_object(
            'count',(SELECT count(*) FROM job_faults WHERE status=group_status),
            'items',(SELECT coalesce(jsonb_agg(jsonb_build_object(
              'id',id,'kind',kind,'correlation_id',correlation_id,
              'occurred_at',occurred_at,'reason_code',reason_code)
              ORDER BY occurred_at DESC,id),'[]'::jsonb)
              FROM (SELECT id,kind,correlation_id,occurred_at,reason_code FROM job_faults
                WHERE status=group_status ORDER BY occurred_at DESC,id LIMIT 20) recent)
          )) AS data FROM (VALUES ('dead','DEAD'),('expired_leases','RUNNING')) g(group_name,group_status)
        )
        SELECT jsonb_build_object(
          'workspace',jsonb_build_object('id',w.id,'label',w.label,'status',w.status),
          'as_of',moment,
          'service_mode',(SELECT m.mode FROM platform.workspace_service_modes m
            WHERE m.workspace_id=w.id AND m.effective_from<=moment
              AND (m.effective_until IS NULL OR m.effective_until>moment)),
          'telegram',(SELECT coalesce(jsonb_agg(jsonb_build_object(
            'connection_id',id,'state',state,'observed_at',observed_at,'reason_code',reason_code
          ) ORDER BY id),'[]'::jsonb) FROM telegram),
          'inbox',(queues.data->'inbox') || '{"source":"platform.inbox_events"}'::jsonb,
          'outbox',(queues.data->'outbox') || '{"source":"app.outbox_events"}'::jsonb,
          'jobs',jobs.data || '{"source":"platform.messaging_jobs"}'::jsonb
        ) INTO result FROM workspace w CROSS JOIN queues CROSS JOIN jobs;
        IF NOT FOUND THEN RAISE EXCEPTION 'NOT_FOUND' USING ERRCODE='P3201'; END IF;
        RETURN result;
      END $$""",
}


def previous_sql():
    from pathlib import Path

    from alembic.script import ScriptDirectory

    scripts = op.get_context().script or ScriptDirectory(str(Path(__file__).resolve().parents[1]))
    previous = scripts.get_revision(down_revision).module
    prior, profile, callers, replace = previous.previous_sql()
    profile, callers = previous.schema_sql(prior, profile, callers, replace)
    return previous, profile, callers, replace


def schema_sql(previous, profile, callers, replace):
    new_callers = {
        name: sql.replace(previous.PROFILE, PROFILE).replace("'0052'", "'0053'")
        for name, sql in callers.items()
    }
    rows = []
    for signature, sql in ({previous.PROFILE: profile} | new_callers | DEFINITIONS).items():
        header, body, _ = sql.split("$$")
        previous_row = re.search(r"\('" + re.escape(signature) + r"',[a-f0-9'\w,]+\),", profile)
        if previous_row is not None:
            profile = replace(profile, previous_row.group(), "")
        allowed = signature in RUNTIME_FUNCTIONS or (
            previous_row is not None and previous_row.group().endswith(",true),")
        )
        language = "plpgsql" if "LANGUAGE plpgsql" in header else "sql"
        rows.append(
            f"('{signature}','{hashlib.sha256(body.encode()).hexdigest()}',"
            f"'{language}',true,'{('s' if ' STABLE ' in header else 'v')}',{str(allowed).lower()})"
        )
    profile = replace(profile, previous.PROFILE, PROFILE)
    profile = profile.replace(" AS (VALUES ", " AS (VALUES " + ",\n".join(rows) + ",\n", 1)
    profile = replace(profile, "FROM functions)=560", "FROM functions)=566")
    profile = replace(profile, "FROM expected)=559", "FROM expected)=565")
    profile = replace(
        profile,
        "'expires_at','revoked_at']::text[]",
        "'expires_at','revoked_at','purpose']::text[]",
    )
    profile = replace(
        profile,
        "('platform.workspaces',ARRAY['id','status','version','created_at']::text[])",
        "('platform.platform_role_assignments',ARRAY['user_account_id','role','granted_at','revoked_at']::text[]),\n"
        "('platform.workspaces',ARRAY['id','status','version','created_at','ops_label']::text[])",
    )
    profile = replace(profile, "FROM tables)=122", "FROM tables)=123")
    return profile.replace(PREVIOUS_NONFUNCTION, NONFUNCTION).replace(
        "'0052'", "'0053'"
    ), new_callers


def upgrade():
    op.execute("""ALTER TABLE platform.auth_sessions ADD COLUMN purpose text NOT NULL DEFAULT 'BUSINESS'
      CHECK (purpose='BUSINESS' OR (purpose='PLATFORM_OPS' AND user_account_id IS NOT NULL))""")
    op.execute("""ALTER TABLE platform.workspaces ADD COLUMN ops_label text UNIQUE
      CHECK (ops_label ~ '^[a-z0-9][a-z0-9-]{0,47}$')""")
    op.execute("""CREATE TABLE platform.platform_role_assignments (
      user_account_id uuid NOT NULL REFERENCES platform.user_accounts(id) ON DELETE RESTRICT,
      role text NOT NULL CHECK (role='PLATFORM_OPERATOR'),
      granted_at timestamptz NOT NULL DEFAULT clock_timestamp() CHECK (isfinite(granted_at)),
      revoked_at timestamptz CHECK (isfinite(revoked_at) AND revoked_at>=granted_at),
      PRIMARY KEY (user_account_id,role))""")
    op.execute("REVOKE ALL ON platform.platform_role_assignments FROM PUBLIC,asm_runtime")
    previous, profile, callers, replace = previous_sql()
    profile, new_callers = schema_sql(previous, profile, callers, replace)
    for sql in (*DEFINITIONS.values(), *new_callers.values(), profile):
        op.execute(sql)
    for function in (*DEFINITIONS, PROFILE):
        op.execute(f"REVOKE ALL ON FUNCTION {function} FROM PUBLIC,asm_runtime")
    for function in RUNTIME_FUNCTIONS:
        op.execute(f"GRANT EXECUTE ON FUNCTION {function} TO asm_runtime")


def downgrade():
    _, _, callers, _ = previous_sql()
    for sql in callers.values():
        op.execute(sql)
    op.execute(f"DROP FUNCTION {PROFILE}")
    for function in reversed(DEFINITIONS):
        op.execute(f"DROP FUNCTION {function}")
    op.execute("DELETE FROM platform.auth_sessions WHERE purpose='PLATFORM_OPS'")
    op.execute("DROP TABLE platform.platform_role_assignments")
    op.execute("ALTER TABLE platform.workspaces DROP COLUMN ops_label")
    op.execute("ALTER TABLE platform.auth_sessions DROP COLUMN purpose")
