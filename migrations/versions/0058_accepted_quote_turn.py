"""Finish turns made up entirely of current Telegram quote acceptances."""

import hashlib
import re

from alembic import op

revision = "0058"
down_revision = "0057"
branch_labels = None
depends_on = None

PROFILE = "platform.accepted_quote_turn_schema_profile()"
MATCH = "platform.accepted_quote_turn(platform.messaging_jobs)"
REPLAY = "platform.accepted_quote_turn_replay(uuid,bytea)"
ENQUEUE = "platform.ai_delivery_enqueue(uuid,uuid)"
NONFUNCTION = "d5f823510e6de2aa2d660fe06bb19e430fb744944d848265baf12ca137786107"

MATCH_SQL = """CREATE FUNCTION platform.accepted_quote_turn(j platform.messaging_jobs)
RETURNS boolean LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
  SELECT coalesce(bool_and((
    r.outcome='ACCEPTED' AND r.kind='ACCEPT' AND a.id IS NOT NULL
    AND m.direction='INBOUND' AND m.content_type='TEXT' AND m.version=1
    AND material.max_edit_at IS NULL AND material.undated_seen IS NOT TRUE AND material.deleted IS NOT TRUE
    AND a.source_version=platform.quote_hash(
      jsonb_build_array(m.version,platform.message_effective(m.workspace_id,m.id)))
  ) IS TRUE),false)
  FROM app.conversation_turns t
  JOIN app.conversations c ON (c.workspace_id,c.id,c.connection_id)
    =(t.workspace_id,t.conversation_id,t.connection_id)
  JOIN app.channel_connections cc ON (cc.workspace_id,cc.business_id,cc.id)
    =(c.workspace_id,c.business_id,c.connection_id)
  JOIN app.conversation_turn_messages member ON (member.workspace_id,member.turn_id)
    =(t.workspace_id,t.id)
  JOIN app.messages m ON (m.workspace_id,m.id,m.conversation_id,m.connection_id)
    =(member.workspace_id,member.message_id,c.id,c.connection_id)
  LEFT JOIN platform.quote_reply_events r ON
    (r.workspace_id,r.inbox_id,r.message_id,r.conversation_id,r.client_id,r.control_generation)
    =(member.workspace_id,member.origin_inbox_id,m.id,c.id,c.client_id,t.control_generation)
  LEFT JOIN app.quotes q ON (q.workspace_id,q.id,q.business_id,q.conversation_id,q.client_id)
    =(r.workspace_id,r.quote_id,c.business_id,c.id,c.client_id)
  LEFT JOIN app.quote_acceptances a ON (a.workspace_id,a.quote_id,a.conversation_id,a.connection_id)
    =(q.workspace_id,q.id,c.id,cc.id)
  LEFT JOIN platform.message_material_targets material ON
    (material.workspace_id,material.message_id,material.client_id)=(m.workspace_id,m.id,c.client_id)
  WHERE (t.workspace_id,t.id,t.revision,t.connection_id)=(j.workspace_id,j.turn_id,j.turn_revision,j.connection_id)
    AND t.state='READY' AND t.control_generation=c.control_generation
    AND current_database()='asm_test' AND cc.provider='TELEGRAM'
$$"""

REPLAY_SQL = """CREATE FUNCTION platform.accepted_quote_turn_replay(p_job uuid,p_claim_hash bytea)
RETURNS jsonb LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
  SELECT jsonb_build_object('code','ACCEPTED_QUOTE_TURN')
    FROM platform.messaging_jobs
    WHERE id=p_job AND accepted_quote_claim_hash=p_claim_hash
$$"""

ORIGINAL_ENQUEUE_SQL = """CREATE OR REPLACE FUNCTION platform.ai_delivery_enqueue(p_job uuid,p_claim uuid) RETURNS jsonb
      LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      DECLARE j platform.messaging_jobs%ROWTYPE; source platform.messaging_jobs%ROWTYPE;
        d platform.ai_deliveries%ROWTYPE; next_job uuid;
      BEGIN
        PERFORM platform.turn_require_isolation();
        IF coalesce(current_setting('asm.actor_kind',true),'')<>'' OR current_database() NOT IN ('asm_local','asm_test') THEN
          RAISE EXCEPTION 'NOT_ALLOWED' USING ERRCODE='P2001'; END IF;
        SELECT * INTO d FROM platform.ai_deliveries WHERE source_job_id=p_job;
        IF FOUND THEN
          IF d.source_claim_hash IS DISTINCT FROM sha256(convert_to(p_claim::text,'UTF8')) THEN RAISE EXCEPTION 'STALE_CLAIM' USING ERRCODE='P2001'; END IF;
          RETURN jsonb_build_object('job_id',d.job_id);
        END IF;
        BEGIN PERFORM platform.messaging_admit(p_job,p_claim);
        EXCEPTION WHEN SQLSTATE 'P2001' THEN
          IF SQLERRM<>'STALE_CLAIM' THEN RAISE; END IF;
          SELECT * INTO d FROM platform.ai_deliveries WHERE source_job_id=p_job AND source_claim_hash=sha256(convert_to(p_claim::text,'UTF8'));
          IF NOT FOUND THEN RAISE; END IF;
          RETURN jsonb_build_object('job_id',d.job_id);
        END;
        source:=platform.messaging_guard(p_job,p_claim); j:=source;
        IF j.kind<>'PROCESS_TURN' OR j.step NOT IN ('TEST_CONSUME','GUARDED_TEXT','ESCALATE_OWNER') THEN RAISE EXCEPTION 'INVALID_INPUT' USING ERRCODE='P2001'; END IF;
        -- This local composite only selects the base snapshot shape. Authority
        -- remains the actual admitted source job/XID and its server-owned Turn.
        j.step:='TEST_CONSUME';
        PERFORM platform.ai_runtime_current(j,NULL);
        IF EXISTS(SELECT 1 FROM platform.messaging_jobs WHERE workspace_id=j.workspace_id AND turn_id=j.turn_id AND turn_revision=j.turn_revision AND step='AI_GENERATE') THEN
          RAISE EXCEPTION 'IDEMPOTENCY_KEY_CONFLICT' USING ERRCODE='P2001'; END IF;
        INSERT INTO platform.messaging_jobs(workspace_id,connection_id,kind,turn_id,turn_revision,step,correlation_id)
          VALUES(j.workspace_id,j.connection_id,'PROCESS_TURN',j.turn_id,j.turn_revision,'AI_GENERATE',j.correlation_id) RETURNING id INTO next_job;
        INSERT INTO platform.ai_deliveries(workspace_id,job_id,source_job_id,source_claim_hash,connection_id,turn_id,turn_revision)
          VALUES(j.workspace_id,next_job,j.id,sha256(convert_to(p_claim::text,'UTF8')),j.connection_id,j.turn_id,j.turn_revision);
        PERFORM platform.messaging_guard(p_job,p_claim);
        UPDATE platform.messaging_jobs SET status='SUCCEEDED',turn_outcome='OBSERVED',error_code=NULL,claim_token=NULL,lease_until=NULL,
          worker_id=NULL,completed_at=clock_timestamp(),version=version+1 WHERE id=j.id;
        RETURN jsonb_build_object('job_id',next_job);
      END $$"""


def previous_sql():
    from pathlib import Path

    from alembic.script import ScriptDirectory

    scripts = op.get_context().script or ScriptDirectory(str(Path(__file__).resolve().parents[1]))
    previous = scripts.get_revision(down_revision).module
    previous_profile, profile, callers, originals, replace = previous.previous_sql()
    profile, installed = previous.schema_sql(previous_profile, profile, callers, originals, replace)
    return previous.PROFILE, profile, {name: installed[name] for name in callers}, replace


def enqueue_sql(replace):
    sql = replace(
        ORIGINAL_ENQUEUE_SQL,
        "d platform.ai_deliveries%ROWTYPE; next_job uuid;",
        """d platform.ai_deliveries%ROWTYPE; next_job uuid; accepted jsonb;
        claim_hash bytea:=sha256(convert_to(p_claim::text,'UTF8'));""",
    )
    sql = replace(
        sql,
        "        SELECT * INTO d FROM platform.ai_deliveries WHERE source_job_id=p_job;",
        """        accepted:=platform.accepted_quote_turn_replay(p_job,claim_hash);
        IF accepted IS NOT NULL THEN RETURN accepted; END IF;
        SELECT * INTO d FROM platform.ai_deliveries WHERE source_job_id=p_job;""",
    )
    sql = replace(
        sql,
        "          IF NOT FOUND THEN RAISE; END IF;",
        """          IF NOT FOUND THEN
            accepted:=platform.accepted_quote_turn_replay(p_job,claim_hash);
            IF accepted IS NOT NULL THEN RETURN accepted; END IF;
            RAISE;
          END IF;""",
    )
    sql = replace(
        sql,
        "        INSERT INTO platform.messaging_jobs",
        """        -- ai_runtime_current holds the authority, conversation and Turn locks.
        -- Every member must have its own current ACCEPTED result from M6.
        IF NOT platform.accepted_quote_turn(j) THEN
          INSERT INTO platform.messaging_jobs""",
    )
    sql = replace(
        sql,
        """          VALUES(j.workspace_id,j.connection_id,'PROCESS_TURN',j.turn_id,j.turn_revision,'AI_GENERATE',j.correlation_id) RETURNING id INTO next_job;
        INSERT INTO platform.ai_deliveries(workspace_id,job_id,source_job_id,source_claim_hash,connection_id,turn_id,turn_revision)
          VALUES(j.workspace_id,next_job,j.id,sha256(convert_to(p_claim::text,'UTF8')),j.connection_id,j.turn_id,j.turn_revision);
        PERFORM""",
        """            VALUES(j.workspace_id,j.connection_id,'PROCESS_TURN',j.turn_id,j.turn_revision,'AI_GENERATE',j.correlation_id) RETURNING id INTO next_job;
          INSERT INTO platform.ai_deliveries(workspace_id,job_id,source_job_id,source_claim_hash,connection_id,turn_id,turn_revision)
            VALUES(j.workspace_id,next_job,j.id,claim_hash,j.connection_id,j.turn_id,j.turn_revision);
        END IF;
        PERFORM""",
    )
    sql = replace(
        sql,
        """          worker_id=NULL,completed_at=clock_timestamp(),version=version+1 WHERE id=j.id;
        RETURN jsonb_build_object('job_id',next_job);""",
        """          worker_id=NULL,completed_at=clock_timestamp(),version=version+1,
          accepted_quote_claim_hash=CASE WHEN next_job IS NULL THEN claim_hash END WHERE id=j.id;
        RETURN CASE WHEN next_job IS NULL THEN jsonb_build_object('code','ACCEPTED_QUOTE_TURN')
          ELSE jsonb_build_object('job_id',next_job) END;""",
    )
    return sql


def schema_sql(previous_profile, profile, callers, replace):
    definitions = {MATCH: MATCH_SQL, REPLAY: REPLAY_SQL, ENQUEUE: enqueue_sql(replace)}
    new_callers = {
        name: sql.replace(previous_profile, PROFILE).replace("'0057'", "'0058'")
        for name, sql in callers.items()
    }
    rows = []
    for signature, sql in ({previous_profile: profile} | new_callers | definitions).items():
        header, body, _ = sql.split("$$")
        prior = re.search(r"\('" + re.escape(signature) + r"',[a-f0-9'\w,]+\),", profile)
        if prior is not None:
            if signature == ENQUEUE:
                assert (
                    hashlib.sha256(ORIGINAL_ENQUEUE_SQL.split("$$")[1].encode()).hexdigest()
                    in prior[0]
                )
            profile = replace(profile, prior[0], "")
        language = "plpgsql" if "LANGUAGE plpgsql" in header else "sql"
        definer = str("SECURITY DEFINER" in header).lower()
        volatility = "s" if " STABLE " in header else "v"
        allowed = str(prior is not None and prior[0].endswith(",true),")).lower()
        digest = hashlib.sha256(body.encode()).hexdigest()
        rows.append(f"('{signature}','{digest}','{language}',{definer},'{volatility}',{allowed})")
    profile = replace(profile, previous_profile, PROFILE)
    profile = profile.replace(" AS (VALUES ", " AS (VALUES " + ",\n".join(rows) + ",\n", 1)
    profile = replace(profile, "FROM functions)=598", "FROM functions)=601")
    profile = replace(profile, "FROM expected)=597", "FROM expected)=600")
    jobs = re.search(r"\('platform.messaging_jobs',ARRAY\[[^\]]+\]::text\[\]\)", profile)
    assert jobs is not None
    columns = jobs.group()
    profile = replace(
        profile, columns, columns.replace("]::text[]", ",'accepted_quote_claim_hash']::text[]")
    )
    profile = replace(
        profile, "029afecfd7c59779321d888d5cbf00983da0a15c3f83e927ce129bf15b2eb074", NONFUNCTION
    )
    return profile.replace("'0057'", "'0058'"), definitions | new_callers


def upgrade():
    previous_profile, profile, callers, replace = previous_sql()
    profile, definitions = schema_sql(previous_profile, profile, callers, replace)
    op.execute("""ALTER TABLE platform.messaging_jobs ADD COLUMN accepted_quote_claim_hash bytea,
        ADD CONSTRAINT accepted_quote_turn_claim_check CHECK (accepted_quote_claim_hash IS NULL OR (
          kind='PROCESS_TURN' AND step IN ('TEST_CONSUME','GUARDED_TEXT','ESCALATE_OWNER')
          AND status='SUCCEEDED' AND turn_outcome IS NOT DISTINCT FROM 'OBSERVED'
          AND octet_length(accepted_quote_claim_hash)=32))""")
    for sql in (*definitions.values(), profile):
        op.execute(sql)
    for signature in (MATCH, REPLAY, PROFILE):
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC,asm_runtime")


def downgrade():
    _, _, callers, _ = previous_sql()
    for sql in (*callers.values(), ORIGINAL_ENQUEUE_SQL):
        op.execute(sql)
    for signature in (PROFILE, REPLAY, MATCH):
        op.execute(f"DROP FUNCTION {signature}")
    op.execute("ALTER TABLE platform.messaging_jobs DROP COLUMN accepted_quote_claim_hash")
