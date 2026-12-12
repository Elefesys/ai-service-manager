"""Admit one current service-request intent from a synthetic Telegram v9 Turn."""

import hashlib
import re

from alembic import op

revision = "0057"
down_revision = "0056"
branch_labels = None
depends_on = None

PROFILE = "platform.telegram_service_request_schema_profile()"
RUNTIME = "platform.ai_runtime_command(uuid,uuid,text,jsonb)"
BEGIN = "platform.service_request_agent_begin(platform.ai_runs,platform.messaging_jobs,jsonb)"
OBSERVE = (
    "platform.telegram_service_request_observe(platform.messaging_jobs,platform.ai_runs,jsonb)"
)
APPLY = "platform.intake_apply_scoped(platform.ai_runs,jsonb,app.service_requests,boolean)"

OBSERVE_SQL = """CREATE FUNCTION platform.telegram_service_request_observe(
 j platform.messaging_jobs,r platform.ai_runs,p jsonb
) RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE c app.channel_connections%ROWTYPE; rights platform.telegram_connection_state%ROWTYPE;
 generation bigint; version bigint; observed jsonb;
BEGIN
 IF current_database()<>'asm_test'
  OR (r.config->>'prompt_revision',r.config->>'schema_revision',r.config->'route'->>'execution',
      r.config->'route'->>'adapter',r.config->'route'->>'eligibility')
      IS DISTINCT FROM ('conversation_v9','conversation_result_v5','FAKE','fake','EVAL_ONLY')
  OR platform.material_object(p,ARRAY['run_id','result','generation','version','observation']) IS NOT TRUE
  OR platform.service_intent_result_valid(p->'result') IS NOT TRUE
  OR p->'result'->'intents'->0->>'name' IS DISTINCT FROM 'prepare_service_request'
  OR p->'result'->'intents'->1 IS NOT NULL THEN
  RAISE EXCEPTION 'NOT_ALLOWED' USING ERRCODE='P2001';
 END IF;
 -- Use the same current claim, completed provider call and delivery binding as the probe.
 PERFORM platform.ai_reply_rights_current(j.id,j.claim_token,r.id);
 SELECT c0.* INTO c FROM app.channel_connections c0 JOIN platform.channel_routes route
  ON (route.workspace_id,route.connection_id,route.provider,route.bot_identity,route.route_key)
    =(c0.workspace_id,c0.id,c0.provider,c0.bot_identity,c0.external_connection_id)
  WHERE (c0.workspace_id,c0.business_id,c0.id,c0.provider,c0.status)
    =(r.workspace_id,r.business_id,r.connection_id,'TELEGRAM','ACTIVE') FOR SHARE OF c0,route;
 IF NOT FOUND THEN RAISE EXCEPTION 'NOT_ALLOWED' USING ERRCODE='P2001'; END IF;

 generation:=(p->>'generation')::bigint; version:=(p->>'version')::bigint;
 IF generation IS NULL OR version IS NULL OR
  (j.telegram_probe_claim,j.telegram_probe_generation,j.telegram_probe_version)
    IS DISTINCT FROM (j.claim_token,generation,version) THEN
  RAISE EXCEPTION 'STALE_CLAIM' USING ERRCODE='P2001';
 END IF;
 SELECT * INTO rights FROM platform.telegram_connection_state
  WHERE (workspace_id,connection_id)=(c.workspace_id,c.id) FOR UPDATE;
 IF rights.connection_id IS NULL OR (rights.bot_identity,rights.external_connection_id)
  IS DISTINCT FROM (c.bot_identity,c.external_connection_id) THEN
  RAISE EXCEPTION 'NOT_ALLOWED' USING ERRCODE='P2001';
 END IF;
 IF (rights.generation,rights.observation_version) IS DISTINCT FROM (generation,version) THEN
  RETURN 'RIGHTS_REFRESH_REQUIRED';
 END IF;
 observed:=platform.telegram_save_observation(c.workspace_id,c.id,generation,version,p->'observation');
 IF observed->>'code' IS DISTINCT FROM 'OBSERVED'
  OR platform.telegram_can_send(c.workspace_id,c.id,r.conversation_id,true) IS NOT TRUE THEN
  RETURN 'RIGHTS_REJECTED';
 END IF;
 RETURN 'OBSERVED';
END $$"""


def previous_sql():
    from pathlib import Path

    from alembic.script import ScriptDirectory

    scripts = op.get_context().script or ScriptDirectory(str(Path(__file__).resolve().parents[1]))
    previous = scripts.get_revision(down_revision).module
    previous_profile, profile, callers, original, replace = previous.previous_sql()
    profile, installed = previous.schema_sql(previous_profile, profile, callers, original, replace)
    m9 = scripts.get_revision("0050").module
    _, _, _, m9_functions, _ = m9.previous_sql()
    m6 = scripts.get_revision("0031").module
    m7 = scripts.get_revision("0037").module
    previous_functions = {
        RUNTIME: m9.ai_runtime(m9_functions[RUNTIME], replace),
        BEGIN: m7.conversation_functions(m6, scripts.get_revision("0021").module)[BEGIN],
        APPLY: replace(
            m6.AGENT_DOMAIN_FUNCTIONS[APPLY], "CREATE FUNCTION", "CREATE OR REPLACE FUNCTION"
        ),
    }
    return (
        previous.PROFILE,
        profile,
        {name: installed[name] for name in callers},
        previous_functions,
        replace,
    )


def runtime_sql(sql, replace):
    sql = replace(
        sql, "tokens integer; cost numeric;", "tokens integer; cost numeric; rights_status text;"
    )
    sql = replace(
        sql,
        "        ELSIF p_op='COMMIT' THEN\n",
        """        ELSIF p_op IN ('COMMIT','TELEGRAM_PREPARE_SERVICE_REQUEST') THEN
          IF p_op='TELEGRAM_PREPARE_SERVICE_REQUEST' THEN
            rights_status:=platform.telegram_service_request_observe(j,r,p);
            IF rights_status IS DISTINCT FROM 'OBSERVED' THEN
              RETURN jsonb_build_object('code',rights_status);
            END IF;
            p:=p-ARRAY['generation','version','observation'];
          END IF;
""",
    )
    return replace(
        sql,
        "          IF r.config->>'prompt_revision'='conversation_v9'\n",
        "          IF p_op='COMMIT' AND r.config->>'prompt_revision'='conversation_v9'\n",
    )


def begin_sql(sql, replace):
    return replace(
        sql,
        "=(c.workspace_id,c.connection_id,c.business_id) AND cc.provider='CONTROLLED' AND cc.status='ACTIVE'",
        """=(c.workspace_id,c.connection_id,c.business_id) AND cc.status='ACTIVE'
        AND (cc.provider='CONTROLLED' OR (
          cc.provider='TELEGRAM' AND r.config->>'prompt_revision'='conversation_v9'
          AND p->'intents'->0->>'name'='prepare_service_request' AND p->'intents'->1 IS NULL
          AND platform.telegram_can_send(c.workspace_id,c.connection_id,c.id,true) IS TRUE
        ))""",
    )


def apply_sql(sql, replace):
    sql = replace(
        sql,
        " selected_service_id text;\nBEGIN\n IF r.config->>'prompt_revision' NOT IN ('conversation_v7','conversation_v8') THEN RETURN; END IF;",
        """ selected_service_id text; telegram_request boolean:=false;
BEGIN
 IF r.config->>'prompt_revision'='conversation_v9' AND p->>'category'='NEW_TATTOO'
  AND current_database()='asm_test' AND EXISTS(SELECT 1 FROM app.channel_connections c
    WHERE (c.workspace_id,c.business_id,c.id,c.provider,c.status)
      =(r.workspace_id,r.business_id,r.connection_id,'TELEGRAM','ACTIVE')) THEN
  telegram_request:=platform.telegram_can_send(r.workspace_id,r.connection_id,r.conversation_id,true) IS TRUE;
 END IF;
 IF r.config->>'prompt_revision' NOT IN ('conversation_v7','conversation_v8') AND NOT telegram_request THEN RETURN; END IF;""",
    )
    return replace(
        sql,
        "IF p_draft.id IS NOT NULL AND (r.config->>'prompt_revision' IS DISTINCT FROM 'conversation_v8'",
        "IF p_draft.id IS NOT NULL AND ((r.config->>'prompt_revision' IS DISTINCT FROM 'conversation_v8' AND NOT telegram_request)",
    )


def schema_sql(previous_profile, profile, callers, old, replace):
    definitions = {
        OBSERVE: OBSERVE_SQL,
        RUNTIME: runtime_sql(old[RUNTIME], replace),
        BEGIN: begin_sql(old[BEGIN], replace),
        APPLY: apply_sql(old[APPLY], replace),
    }
    new_callers = {
        name: sql.replace(previous_profile, PROFILE).replace("'0056'", "'0057'")
        for name, sql in callers.items()
    }
    rows = []
    for signature, sql in ({previous_profile: profile} | new_callers | definitions).items():
        header, body, _ = sql.split("$$")
        prior = re.search(r"\('" + re.escape(signature) + r"',[a-f0-9'\w,]+\),", profile)
        if prior is not None:
            if signature in old:
                assert (
                    hashlib.sha256(old[signature].split("$$")[1].encode()).hexdigest() in prior[0]
                )
            profile = replace(profile, prior[0], "")
        language = "plpgsql" if "LANGUAGE plpgsql" in header else "sql"
        definer = str("SECURITY DEFINER" in header).lower()
        volatility = "i" if " IMMUTABLE " in header else "s" if " STABLE " in header else "v"
        allowed = str(prior is not None and prior[0].endswith(",true),")).lower()
        digest = hashlib.sha256(body.encode()).hexdigest()
        rows.append(f"('{signature}','{digest}','{language}',{definer},'{volatility}',{allowed})")
    profile = replace(profile, previous_profile, PROFILE)
    profile = profile.replace(" AS (VALUES ", " AS (VALUES " + ",\n".join(rows) + ",\n", 1)
    profile = replace(profile, "FROM functions)=596", "FROM functions)=598")
    profile = replace(profile, "FROM expected)=595", "FROM expected)=597")
    return profile.replace("'0056'", "'0057'"), definitions | new_callers


def upgrade():
    previous_profile, profile, callers, originals, replace = previous_sql()
    profile, definitions = schema_sql(previous_profile, profile, callers, originals, replace)
    for sql in (*definitions.values(), profile):
        op.execute(sql)
    for signature in (OBSERVE, PROFILE):
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC,asm_runtime")


def downgrade():
    _, _, callers, originals, _ = previous_sql()
    for sql in (*callers.values(), *originals.values()):
        op.execute(sql)
    for signature in (PROFILE, OBSERVE):
        op.execute(f"DROP FUNCTION {signature}")
