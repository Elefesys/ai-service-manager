"""Give Platform Support revocable access to one request's revision metadata."""

import hashlib
import re

from alembic import op

revision = "0054"
down_revision = "0053"
branch_labels = None
depends_on = None

PREVIOUS_NONFUNCTION = "d4e2f35799e8a588d6430986953b038b1d74987a1b87912d8cc4319e2e0cd17f"
NONFUNCTION = "e59011c095a3d566e2617c3a455de76be588fe1b99e8a8b6c53e4334aa492ce4"

PROFILE = "platform.support_access_schema_profile()"
OWNER = "platform.support_access_owner(text,uuid,uuid,uuid)"
OWNER_VIEW = "platform.support_access_owner_view(platform.support_access_grants)"
STAFF = "platform.support_access_staff(text,uuid,uuid,uuid,text)"
OWNER_LIST = "platform.support_access_owner_list(text,uuid,uuid,uuid)"
ISSUE = "platform.support_access_issue(text,uuid,uuid,uuid,uuid,text,integer,text)"
REVOKE = "platform.support_access_revoke(text,uuid,uuid,uuid,uuid)"
OPS_LIST = "platform.support_access_ops_list(text,uuid)"
READ = "platform.support_access_read(text,uuid,uuid,uuid,uuid)"
RUNTIME_FUNCTIONS = (STAFF, OWNER_LIST, ISSUE, REVOKE, OPS_LIST, READ)

TABLES = {
    "platform.support_access_grants": """CREATE TABLE platform.support_access_grants (
      id uuid PRIMARY KEY DEFAULT uuidv7(),
      workspace_id uuid NOT NULL,
      business_id uuid NOT NULL,
      request_id uuid NOT NULL,
      owner_id uuid NOT NULL REFERENCES platform.user_accounts(id) ON DELETE RESTRICT,
      operator_id uuid NOT NULL REFERENCES platform.user_accounts(id) ON DELETE RESTRICT,
      operator_granted_at timestamptz NOT NULL CHECK (isfinite(operator_granted_at)),
      scope text NOT NULL DEFAULT 'REQUEST_REVISION_READ' CHECK (scope='REQUEST_REVISION_READ'),
      reason text NOT NULL CHECK (reason=btrim(reason) AND char_length(reason) BETWEEN 1 AND 240),
      command_key text NOT NULL CHECK (char_length(command_key) BETWEEN 1 AND 128),
      ttl_minutes integer NOT NULL CHECK (ttl_minutes BETWEEN 1 AND 60),
      issued_at timestamptz NOT NULL CHECK (isfinite(issued_at)),
      expires_at timestamptz NOT NULL CHECK (isfinite(expires_at) AND expires_at>issued_at),
      revoked_at timestamptz CHECK (isfinite(revoked_at) AND revoked_at>=issued_at),
      revoked_by uuid REFERENCES platform.user_accounts(id) ON DELETE RESTRICT,
      UNIQUE(workspace_id,owner_id,command_key),
      FOREIGN KEY(workspace_id,business_id) REFERENCES app.businesses(workspace_id,id) ON DELETE RESTRICT,
      FOREIGN KEY(workspace_id,request_id) REFERENCES app.service_requests(workspace_id,id) ON DELETE RESTRICT,
      CHECK (owner_id<>operator_id),
      CHECK ((revoked_at IS NULL)=(revoked_by IS NULL))
    )""",
    "platform.support_access_audit": """CREATE TABLE platform.support_access_audit (
      correlation_id uuid PRIMARY KEY,
      occurred_at timestamptz NOT NULL DEFAULT clock_timestamp() CHECK (isfinite(occurred_at)),
      actor_id uuid NOT NULL REFERENCES platform.user_accounts(id) ON DELETE RESTRICT,
      actor_kind text NOT NULL,
      workspace_id uuid NOT NULL,
      business_id uuid NOT NULL,
      request_id uuid NOT NULL,
      grant_id uuid NOT NULL,
      action text NOT NULL,
      outcome text NOT NULL,
      reason_code text NOT NULL,
      CHECK (
        (actor_kind='OWNER' AND outcome='ALLOWED' AND
          ((action='ISSUED' AND reason_code='OWNER_CONFIRMED') OR
           (action='REVOKED' AND reason_code='OWNER_REVOKED'))) OR
        (actor_kind='PLATFORM_SUPPORT' AND action='READ' AND
          ((outcome='ALLOWED' AND reason_code='ACTIVE_GRANT') OR
           (outcome='DENIED' AND reason_code IN
             ('ROLE_REQUIRED','GRANT_REQUIRED','GRANT_REVOKED','GRANT_EXPIRED','SUBJECT_UNAVAILABLE'))))
      )
    )""",
}

DEFINITIONS = {
    OWNER: """CREATE FUNCTION platform.support_access_owner(
      p_hash text,p_workspace uuid,p_business uuid,p_request uuid)
      RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      DECLARE actor uuid;
        locked platform.auth_sessions%ROWTYPE;
      BEGIN
        locked := platform.auth_lock_session(p_hash,false);
        actor := locked.user_account_id;
        IF actor IS NULL THEN RAISE EXCEPTION 'SESSION_REQUIRED' USING ERRCODE='P3201'; END IF;
        IF locked.purpose<>'BUSINESS' THEN
          RAISE EXCEPTION 'ACCESS_DENIED' USING ERRCODE='P3201';
        END IF;
        PERFORM 1 FROM platform.workspace_memberships m JOIN platform.workspaces w
          ON w.id=m.workspace_id
          WHERE m.workspace_id=p_workspace AND m.user_account_id=actor
            AND m.role='OWNER' AND m.status='ACTIVE' AND w.status='ACTIVE' FOR SHARE OF m,w;
        IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED' USING ERRCODE='P3201'; END IF;
        PERFORM 1 FROM app.service_requests r JOIN app.businesses b
          ON (b.workspace_id,b.id)=(r.workspace_id,r.business_id)
          WHERE (r.workspace_id,r.business_id,r.id)=(p_workspace,p_business,p_request)
            AND b.status='ACTIVE' FOR SHARE OF r,b;
        IF NOT FOUND THEN RAISE EXCEPTION 'NOT_FOUND' USING ERRCODE='P3201'; END IF;
        RETURN actor;
      END $$""",
    OWNER_VIEW: """CREATE FUNCTION platform.support_access_owner_view(p_grant platform.support_access_grants)
      RETURNS jsonb LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      SELECT jsonb_build_object(
        'id',p_grant.id,'request_id',p_grant.request_id,'operator_id',p_grant.operator_id,
        'operator_login',(SELECT login FROM platform.auth_credentials WHERE user_account_id=p_grant.operator_id),
        'scope',p_grant.scope,'reason',p_grant.reason,'issued_at',p_grant.issued_at,
        'expires_at',p_grant.expires_at,'revoked_at',p_grant.revoked_at,
        'status',CASE WHEN p_grant.revoked_at IS NOT NULL THEN 'REVOKED'
          WHEN p_grant.expires_at<=clock_timestamp() THEN 'EXPIRED'
          WHEN NOT EXISTS (
            SELECT 1 FROM platform.platform_role_assignments r
            WHERE r.user_account_id=p_grant.operator_id AND r.role='PLATFORM_OPERATOR'
              AND r.granted_at=p_grant.operator_granted_at AND r.revoked_at IS NULL
          ) THEN 'ROLE_INACTIVE'
          ELSE 'ACTIVE' END)
      $$""",
    STAFF: """CREATE FUNCTION platform.support_access_staff(
      p_hash text,p_workspace uuid,p_business uuid,p_request uuid,p_login text)
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      DECLARE actor uuid;
      BEGIN
        actor := platform.support_access_owner(p_hash,p_workspace,p_business,p_request);
        RETURN (
          SELECT jsonb_build_object('id',a.id,'login',c.login)
          FROM platform.auth_credentials c JOIN platform.user_accounts a ON a.id=c.user_account_id
          JOIN platform.platform_role_assignments r ON r.user_account_id=a.id
          WHERE c.login=p_login AND a.id<>actor AND a.status='ACTIVE'
            AND r.role='PLATFORM_OPERATOR' AND r.revoked_at IS NULL AND r.granted_at<=clock_timestamp()
        );
      END $$""",
    OWNER_LIST: """CREATE FUNCTION platform.support_access_owner_list(
      p_hash text,p_workspace uuid,p_business uuid,p_request uuid)
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      BEGIN
        PERFORM platform.support_access_owner(p_hash,p_workspace,p_business,p_request);
        RETURN (
          SELECT coalesce(jsonb_agg(platform.support_access_owner_view(g) ORDER BY g.issued_at DESC,g.id DESC),'[]')
          FROM platform.support_access_grants g
          WHERE (g.workspace_id,g.business_id,g.request_id)=(p_workspace,p_business,p_request)
        );
      END $$""",
    ISSUE: """CREATE FUNCTION platform.support_access_issue(
      p_hash text,p_workspace uuid,p_business uuid,p_request uuid,
      p_operator uuid,p_reason text,p_minutes integer,p_key text)
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      DECLARE actor uuid;
        assignment timestamptz;
        moment timestamptz;
        grant_row platform.support_access_grants%ROWTYPE;
      BEGIN
        actor := platform.support_access_owner(p_hash,p_workspace,p_business,p_request);
        IF actor=p_operator THEN RAISE EXCEPTION 'ACCESS_DENIED' USING ERRCODE='P3201'; END IF;
        IF p_operator IS NULL OR p_reason IS NULL OR p_reason<>btrim(p_reason)
          OR char_length(p_reason) NOT BETWEEN 1 AND 240 OR p_minutes IS NULL
          OR p_minutes NOT BETWEEN 1 AND 60 OR p_key IS NULL
          OR char_length(p_key) NOT BETWEEN 1 AND 128 THEN
          RAISE EXCEPTION 'INVALID_REQUEST' USING ERRCODE='P3201';
        END IF;
        PERFORM pg_advisory_xact_lock(hashtextextended(
          'support_access_issue:'||p_workspace::text||':'||actor::text||':'||p_key,0));
        SELECT * INTO grant_row FROM platform.support_access_grants
          WHERE workspace_id=p_workspace AND owner_id=actor AND command_key=p_key;
        IF FOUND THEN
          IF (grant_row.business_id,grant_row.request_id,grant_row.operator_id,grant_row.reason,grant_row.ttl_minutes)
             IS DISTINCT FROM (p_business,p_request,p_operator,p_reason,p_minutes) THEN
            RAISE EXCEPTION 'COMMAND_CONFLICT' USING ERRCODE='P3201';
          END IF;
          RETURN platform.support_access_owner_view(grant_row);
        END IF;
        SELECT r.granted_at INTO assignment FROM platform.platform_role_assignments r
          JOIN platform.user_accounts a ON a.id=r.user_account_id
          JOIN platform.auth_credentials c ON c.user_account_id=a.id
          WHERE a.id=p_operator AND a.status='ACTIVE'
            AND r.role='PLATFORM_OPERATOR' AND r.revoked_at IS NULL AND r.granted_at<=clock_timestamp()
          FOR SHARE OF a,c,r;
        IF NOT FOUND THEN RAISE EXCEPTION 'ACCESS_DENIED' USING ERRCODE='P3201'; END IF;
        moment := clock_timestamp();
        INSERT INTO platform.support_access_grants(
          workspace_id,business_id,request_id,owner_id,operator_id,operator_granted_at,
          reason,command_key,ttl_minutes,issued_at,expires_at)
        VALUES(p_workspace,p_business,p_request,actor,p_operator,assignment,p_reason,p_key,
          p_minutes,moment,moment+make_interval(mins=>p_minutes))
        RETURNING * INTO grant_row;
        INSERT INTO platform.support_access_audit(
          correlation_id,actor_id,actor_kind,workspace_id,business_id,request_id,grant_id,action,outcome,reason_code)
        VALUES(uuidv7(),actor,'OWNER',p_workspace,p_business,p_request,grant_row.id,'ISSUED','ALLOWED','OWNER_CONFIRMED');
        RETURN platform.support_access_owner_view(grant_row);
      END $$""",
    REVOKE: """CREATE FUNCTION platform.support_access_revoke(
      p_hash text,p_workspace uuid,p_business uuid,p_request uuid,p_grant uuid)
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      DECLARE actor uuid;
        grant_row platform.support_access_grants%ROWTYPE;
      BEGIN
        actor := platform.support_access_owner(p_hash,p_workspace,p_business,p_request);
        SELECT * INTO grant_row FROM platform.support_access_grants
          WHERE (workspace_id,business_id,request_id,id)=(p_workspace,p_business,p_request,p_grant) FOR UPDATE;
        IF NOT FOUND THEN RAISE EXCEPTION 'NOT_FOUND' USING ERRCODE='P3201'; END IF;
        IF grant_row.revoked_at IS NULL THEN
          UPDATE platform.support_access_grants SET revoked_at=clock_timestamp(),revoked_by=actor
            WHERE id=p_grant RETURNING * INTO grant_row;
          INSERT INTO platform.support_access_audit(
            correlation_id,actor_id,actor_kind,workspace_id,business_id,request_id,grant_id,action,outcome,reason_code)
          VALUES(uuidv7(),actor,'OWNER',p_workspace,p_business,p_request,p_grant,'REVOKED','ALLOWED','OWNER_REVOKED');
        END IF;
        RETURN platform.support_access_owner_view(grant_row);
      END $$""",
    OPS_LIST: """CREATE FUNCTION platform.support_access_ops_list(p_hash text,p_workspace uuid)
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      DECLARE locked platform.auth_sessions%ROWTYPE;
      BEGIN
        locked := platform.ops_require_session(p_hash);
        RETURN (
          SELECT coalesce(jsonb_agg(jsonb_build_object(
            'id',g.id,'business_id',g.business_id,'request_id',g.request_id,'expires_at',g.expires_at)
            ORDER BY g.expires_at,g.id),'[]')
          FROM platform.support_access_grants g
          JOIN platform.platform_role_assignments r ON r.user_account_id=g.operator_id AND r.role='PLATFORM_OPERATOR'
          JOIN platform.workspaces w ON w.id=g.workspace_id
          JOIN app.businesses b ON (b.workspace_id,b.id)=(g.workspace_id,g.business_id)
          WHERE g.workspace_id=p_workspace AND g.operator_id=locked.user_account_id
            AND g.operator_granted_at=r.granted_at AND g.revoked_at IS NULL AND g.expires_at>clock_timestamp()
            AND w.status='ACTIVE' AND b.status='ACTIVE'
        );
      END $$""",
    READ: """CREATE FUNCTION platform.support_access_read(
      p_hash text,p_workspace uuid,p_business uuid,p_request uuid,p_grant uuid)
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      DECLARE locked platform.auth_sessions%ROWTYPE;
        assignment timestamptz;
        grant_row platform.support_access_grants%ROWTYPE;
        subject_state text;
        subject_revision bigint;
        reason text;
      BEGIN
        locked := platform.auth_lock_session(p_hash,false);
        IF locked.user_account_id IS NULL THEN
          RAISE EXCEPTION 'SESSION_REQUIRED' USING ERRCODE='P3201';
        END IF;
        IF locked.purpose<>'PLATFORM_OPS' THEN
          RAISE EXCEPTION 'ACCESS_DENIED' USING ERRCODE='P3201';
        END IF;
        SELECT granted_at INTO assignment FROM platform.platform_role_assignments
          WHERE user_account_id=locked.user_account_id AND role='PLATFORM_OPERATOR'
            AND revoked_at IS NULL AND granted_at<=locked.created_at FOR SHARE;
        IF assignment IS NULL THEN
          reason := 'ROLE_REQUIRED';
        ELSE
          SELECT * INTO grant_row FROM platform.support_access_grants
            WHERE (id,workspace_id,business_id,request_id,operator_id,operator_granted_at)
              =(p_grant,p_workspace,p_business,p_request,locked.user_account_id,assignment)
              AND scope='REQUEST_REVISION_READ'
            FOR SHARE;
          IF NOT FOUND THEN
            reason := 'GRANT_REQUIRED';
          ELSIF grant_row.revoked_at IS NOT NULL THEN
            reason := 'GRANT_REVOKED';
          ELSIF grant_row.expires_at<=clock_timestamp() THEN
            reason := 'GRANT_EXPIRED';
          ELSE
            SELECT r.state,r.revision INTO subject_state,subject_revision
            FROM app.service_requests r JOIN app.businesses b
              ON (b.workspace_id,b.id)=(r.workspace_id,r.business_id)
            JOIN platform.workspaces w ON w.id=r.workspace_id
            WHERE (r.workspace_id,r.business_id,r.id)=(p_workspace,p_business,p_request)
              AND w.status='ACTIVE' AND b.status='ACTIVE' FOR SHARE OF r,b,w;
            IF grant_row.expires_at<=clock_timestamp() THEN
              reason := 'GRANT_EXPIRED';
            ELSIF NOT FOUND THEN
              reason := 'SUBJECT_UNAVAILABLE';
            ELSIF locked.expires_at<=clock_timestamp() THEN
              RAISE EXCEPTION 'SESSION_REQUIRED' USING ERRCODE='P3201';
            ELSE
              reason := 'ACTIVE_GRANT';
            END IF;
          END IF;
        END IF;
        INSERT INTO platform.support_access_audit(
          correlation_id,actor_id,actor_kind,workspace_id,business_id,request_id,grant_id,action,outcome,reason_code)
        VALUES(uuidv7(),locked.user_account_id,'PLATFORM_SUPPORT',p_workspace,p_business,p_request,p_grant,'READ',
          CASE WHEN reason='ACTIVE_GRANT' THEN 'ALLOWED' ELSE 'DENIED' END,reason);
        IF reason<>'ACTIVE_GRANT' THEN RETURN NULL; END IF;
        RETURN jsonb_build_object('request_id',p_request,'state',subject_state,'revision',subject_revision::text);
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
        name: sql.replace(previous.PROFILE, PROFILE).replace("'0053'", "'0054'")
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
    profile = replace(profile, "FROM functions)=566", "FROM functions)=575")
    profile = replace(profile, "FROM expected)=565", "FROM expected)=574")
    profile = replace(
        profile,
        "('platform.workspaces',ARRAY",
        "('platform.support_access_audit',ARRAY['correlation_id','occurred_at','actor_id','actor_kind','workspace_id','business_id','request_id','grant_id','action','outcome','reason_code']::text[]),\n"
        "('platform.support_access_grants',ARRAY['id','workspace_id','business_id','request_id','owner_id','operator_id','operator_granted_at','scope','reason','command_key','ttl_minutes','issued_at','expires_at','revoked_at','revoked_by']::text[]),\n"
        "('platform.workspaces',ARRAY",
    )
    profile = replace(profile, "FROM tables)=123", "FROM tables)=125")
    return profile.replace(PREVIOUS_NONFUNCTION, NONFUNCTION).replace(
        "'0053'", "'0054'"
    ), new_callers


def upgrade():
    for table, statement in TABLES.items():
        op.execute(statement)
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY support_access_migrator ON {table} TO asm_migrator USING(true) WITH CHECK(true)"
        )
        op.execute(f"REVOKE ALL ON {table} FROM PUBLIC,asm_runtime")
    op.execute("""CREATE INDEX support_access_grants_subject_idx
      ON platform.support_access_grants(workspace_id,business_id,request_id,issued_at)""")
    op.execute("""CREATE INDEX support_access_grants_operator_idx
      ON platform.support_access_grants(operator_id,workspace_id,expires_at) WHERE revoked_at IS NULL""")
    op.execute("""CREATE INDEX support_access_audit_subject_idx
      ON platform.support_access_audit(workspace_id,request_id,occurred_at)""")
    previous, profile, callers, replace = previous_sql()
    profile, new_callers = schema_sql(previous, profile, callers, replace)
    for sql in (*DEFINITIONS.values(), *new_callers.values(), profile):
        op.execute(sql)
    for function in (*DEFINITIONS, PROFILE):
        op.execute(f"REVOKE ALL ON FUNCTION {function} FROM PUBLIC,asm_runtime")
    for function in RUNTIME_FUNCTIONS:
        op.execute(f"GRANT EXECUTE ON FUNCTION {function} TO asm_runtime")


def downgrade():
    # Serialize the empty-history check with grant and audit writers until the migration commits.
    op.execute(
        "LOCK TABLE platform.support_access_grants, platform.support_access_audit "
        "IN ACCESS EXCLUSIVE MODE"
    )
    op.execute("""DO $$ BEGIN
      IF EXISTS (SELECT 1 FROM platform.support_access_grants)
        OR EXISTS (SELECT 1 FROM platform.support_access_audit)
      THEN RAISE EXCEPTION 'SUPPORT_ACCESS_DURABLE_DATA' USING ERRCODE='55000';
      END IF;
    END $$""")
    _, _, callers, _ = previous_sql()
    for sql in callers.values():
        op.execute(sql)
    op.execute(f"DROP FUNCTION {PROFILE}")
    for function in reversed(DEFINITIONS):
        op.execute(f"DROP FUNCTION {function}")
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE {table}")
