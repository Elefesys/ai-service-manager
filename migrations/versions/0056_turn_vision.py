"""Admit client-reference Vision from the current synthetic AI generation job."""

import hashlib
import re

from alembic import op

revision = "0056"
down_revision = "0055"
branch_labels = None
depends_on = None

PROFILE = "platform.turn_vision_schema_profile()"
PREVIOUS_NONFUNCTION = "659e515457c760f50c65d8f00319b33e78771dab161b8afff8f78ebd5c6d7184"
NONFUNCTION = "029afecfd7c59779321d888d5cbf00983da0a15c3f83e927ce129bf15b2eb074"
SOURCE = "platform.vision_reserve_source(uuid,uuid,text,uuid,uuid,uuid,platform.ai_runs,bytea)"
OWNER_RESERVE = "platform.vision_private_reserve(uuid,uuid,text,uuid,uuid,uuid)"
COMMAND = "platform.turn_vision(uuid,uuid,uuid,text,uuid,uuid)"
IMMUTABLE = "platform.portfolio_immutable()"
RUNTIME_FUNCTIONS = (COMMAND,)
VISION_COLUMN = "turn_claim_hash"

OWNER_WRAPPER = """CREATE OR REPLACE FUNCTION platform.vision_private_reserve(
 ws uuid,business uuid,source_kind text,source uuid,source_version uuid,session uuid
) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN
 RETURN platform.vision_reserve_source(ws,business,source_kind,source,source_version,session,NULL,NULL);
END $$"""

TURN_COMMAND = """CREATE FUNCTION platform.turn_vision(
 p_job uuid,p_claim uuid,p_run uuid,p_op text,p_analysis uuid,p_ticket uuid
) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE j platform.messaging_jobs%ROWTYPE; r platform.ai_runs%ROWTYPE;
 a platform.vision_analyses%ROWTYPE; s platform.portfolio_ai_sessions%ROWTYPE; fresh jsonb;
 reservation jsonb; cost numeric; usage jsonb; pin jsonb;
 reserved_hash bytea:=sha256(convert_to(concat_ws('|',p_run,p_claim,'RESERVED'),'UTF8'));
 dispatched_hash bytea:=sha256(convert_to(concat_ws('|',p_run,p_claim,'DISPATCHED'),'UTF8'));
BEGIN
 PERFORM platform.turn_require_isolation();
 j:=platform.messaging_guard(p_job,p_claim);
 IF current_database()<>'asm_test' OR (j.kind,j.step) IS DISTINCT FROM ('PROCESS_TURN','AI_GENERATE')
  OR p_op IS NULL OR p_op NOT IN ('RESERVE','DISPATCH','APPLY')
  OR (p_analysis IS NULL)<>(p_op='RESERVE') OR (p_ticket IS NULL)<>(p_op='RESERVE') THEN
  RAISE EXCEPTION 'NOT_ALLOWED' USING ERRCODE='P2001';
 END IF;

 SELECT * INTO r FROM platform.ai_runs WHERE workspace_id=j.workspace_id AND job_id=j.id AND id=p_run FOR UPDATE;
 IF r.id IS NULL OR r.config->>'prompt_revision' NOT IN ('conversation_v7','conversation_v8','conversation_v9')
  OR (r.config->'route'->>'execution',r.config->'route'->>'adapter',r.config->'route'->>'eligibility')
     IS DISTINCT FROM ('FAKE','fake','EVAL_ONLY')
  OR r.calls_used<>0 OR r.result IS NOT NULL OR r.deadline<=clock_timestamp()
  OR r.search_refs IS NOT NULL
  OR EXISTS(SELECT 1 FROM platform.knowledge_embedding_calls WHERE workspace_id=r.workspace_id AND run_id=r.id) THEN
  RAISE EXCEPTION 'NOT_ALLOWED' USING ERRCODE='P2001';
 END IF;
 fresh:=platform.ai_runtime_current(j,r.snapshot);
 IF fresh->'binding' IS DISTINCT FROM r.binding OR platform.ai_knowledge_current(r) IS NOT TRUE
  OR platform.knowledge_runtime_current(r) IS NOT TRUE THEN
  RAISE EXCEPTION 'AI_STALE' USING ERRCODE='P2001';
 END IF;
 IF r.media_pin->>'availability' IS DISTINCT FROM 'READY' OR r.media_pin->>'analysis_id' IS NOT NULL
  OR NOT EXISTS(SELECT 1 FROM app.conversation_turn_messages tm
    WHERE (tm.workspace_id,tm.conversation_id,tm.connection_id,tm.turn_id,tm.message_id)=
          (r.workspace_id,r.conversation_id,r.connection_id,r.turn_id,(r.media_pin->>'message_id')::uuid)) THEN
  IF p_op='RESERVE' THEN RETURN NULL; END IF;
  RAISE EXCEPTION 'AI_STALE' USING ERRCODE='P2001';
 END IF;
 -- Lock the same file version after the conversation/Turn guards. No I/O occurs here.
 PERFORM 1 FROM app.file_objects f
  WHERE (f.workspace_id,f.conversation_id,f.message_id,f.id,f.version,f.sha256,f.status)=
        (r.workspace_id,r.conversation_id,(r.media_pin->>'message_id')::uuid,
         (r.media_pin->>'file_id')::uuid,(r.media_pin->>'file_version')::bigint,r.media_pin->>'source_sha256','READY')
  FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'AI_STALE' USING ERRCODE='P2001'; END IF;

 -- Apply the recorded Telegram generation and right. Reply still requires its own fresh probe.
 IF EXISTS(SELECT 1 FROM app.channel_connections c
    WHERE (c.workspace_id,c.id,c.provider)=(r.workspace_id,r.connection_id,'TELEGRAM'))
 THEN
  PERFORM 1 FROM platform.telegram_connection_state ts
   JOIN app.channel_connections c ON (c.workspace_id,c.id)=(ts.workspace_id,ts.connection_id)
   WHERE (ts.workspace_id,ts.connection_id)=(r.workspace_id,r.connection_id)
    AND (ts.bot_identity,ts.external_connection_id)=(c.bot_identity,c.external_connection_id)
    AND ts.observed_generation=ts.generation AND ts.is_enabled IS TRUE AND ts.can_reply IS TRUE
   FOR SHARE OF ts;
  IF NOT FOUND THEN RAISE EXCEPTION 'NOT_ALLOWED' USING ERRCODE='P2001'; END IF;
 END IF;

 IF p_op='RESERVE' THEN
  reservation:=platform.vision_reserve_source(r.workspace_id,r.business_id,'CLIENT_REFERENCE',
    r.conversation_id,NULL,r.portfolio_session_id,r,reserved_hash);
  cost:=greatest(r.cost_reserved,platform.portfolio_auxiliary_cost(
    r.workspace_id,r.business_id,r.client_id,r.conversation_id,r.media_pin,r.id));
  IF cost>(r.config->'limits'->>'cost_budget')::numeric THEN
   RAISE EXCEPTION 'AI_BUDGET' USING ERRCODE='P2001';
  END IF;
  UPDATE platform.ai_runs SET cost_reserved=cost WHERE workspace_id=r.workspace_id AND id=r.id;
  RETURN reservation;
 END IF;

 SELECT * INTO s FROM platform.portfolio_ai_sessions
  WHERE (workspace_id,business_id,id,conversation_id,client_id)=
        (r.workspace_id,r.business_id,r.portfolio_session_id,r.conversation_id,r.client_id)
  FOR UPDATE;
 IF s.id IS NULL OR s.execution<>'CONTROLLED' OR s.eligibility<>'EVAL_ONLY'
  OR s.revoked_at IS NOT NULL OR s.expires_at<=clock_timestamp()
  OR platform.messaging_lock_owner(s.workspace_id,s.actor_user_account_id) IS NOT TRUE THEN
  RAISE EXCEPTION 'NOT_ALLOWED' USING ERRCODE='P2001';
 END IF;
 SELECT * INTO a FROM platform.vision_analyses
  WHERE (workspace_id,business_id,id,session_id,conversation_id,client_id)=
        (r.workspace_id,r.business_id,p_analysis,s.id,r.conversation_id,r.client_id) FOR UPDATE;
 IF a.id IS NULL OR a.source_kind<>'CLIENT_REFERENCE' OR a.media_pin IS DISTINCT FROM r.media_pin
  OR a.invalidated_at IS NOT NULL OR a.deadline<=clock_timestamp()
  OR a.turn_claim_hash IS DISTINCT FROM (CASE WHEN p_op='DISPATCH' THEN reserved_hash ELSE dispatched_hash END)
  OR a.ticket_hash IS DISTINCT FROM sha256(convert_to(p_ticket::text,'UTF8')) THEN
  RAISE EXCEPTION 'AI_STALE' USING ERRCODE='P2001';
 END IF;
 usage:=platform.portfolio_session_usage(s.workspace_id,s.business_id,s.id);
 cost:=greatest(r.cost_reserved,platform.portfolio_auxiliary_cost(
  r.workspace_id,r.business_id,r.client_id,r.conversation_id,r.media_pin,r.id));
 IF (usage->>'calls')::integer>s.max_calls OR (usage->>'held_cost')::numeric>s.max_cost
  OR cost>(r.config->'limits'->>'cost_budget')::numeric THEN
  RAISE EXCEPTION 'AI_BUDGET' USING ERRCODE='P2001';
 END IF;

 IF p_op='DISPATCH' AND a.state='RESERVED' THEN
  UPDATE platform.vision_analyses SET turn_claim_hash=dispatched_hash WHERE id=a.id;
  RETURN NULL;
 ELSIF p_op='APPLY' AND a.state='SUCCESS' AND a.applied_at IS NULL THEN
  UPDATE platform.vision_analyses SET applied_at=clock_timestamp() WHERE id=a.id;
  pin:=platform.portfolio_media_pin(r.workspace_id,r.business_id,r.client_id,r.conversation_id,true);
  IF pin->>'analysis_id' IS DISTINCT FROM a.id::text THEN
   RAISE EXCEPTION 'AI_STALE' USING ERRCODE='P2001';
  END IF;
  UPDATE platform.ai_runs SET media_pin=pin,cost_reserved=cost WHERE workspace_id=r.workspace_id AND id=r.id;
  RETURN jsonb_build_object('analysis_id',a.id);
 END IF;
 RAISE EXCEPTION 'AI_INCOMPLETE' USING ERRCODE='P2001';
END $$"""


def previous_sql():
    from pathlib import Path

    from alembic.script import ScriptDirectory

    scripts = op.get_context().script or ScriptDirectory(str(Path(__file__).resolve().parents[1]))
    previous = scripts.get_revision(down_revision).module
    prior, profile, callers, replace = previous.previous_sql()
    profile, callers = previous.schema_sql(prior, profile, callers, replace)
    original = scripts.get_revision("0021").module.FUNCTIONS
    return previous, profile, callers, original, replace


def reserve_sql(original, replace):
    # Share the existing source identity, manifest, replay and row insertion with OWNER.
    sql = replace(
        original,
        "platform.vision_private_reserve(ws uuid,business uuid,source_kind text,source uuid,source_version uuid,session uuid)",
        "platform.vision_reserve_source(ws uuid,business uuid,source_kind text,source uuid,source_version uuid,session uuid,p_run platform.ai_runs,p_turn_claim_hash bytea)",
    )
    sql = replace(
        sql,
        "s:=platform.portfolio_session_lock(ws,business,session,3.89);",
        """IF p_run.id IS NULL THEN
  s:=platform.portfolio_session_lock(ws,business,session,3.89);
 ELSE
  s:=platform.intake_delivery_session_lock(ws,business,session,3.89);
  actor:=s.actor_user_account_id;
  IF pin IS DISTINCT FROM p_run.media_pin THEN RAISE EXCEPTION 'SOURCE_STALE' USING ERRCODE='P2901'; END IF;
 END IF;""",
    )
    sql = replace(
        sql, "reserved_at,deadline,created_by)", "reserved_at,deadline,created_by,turn_claim_hash)"
    )
    return replace(
        sql,
        "least(moment+interval '30 seconds',s.expires_at),actor)",
        "least(moment+interval '30 seconds',s.expires_at,p_run.deadline),actor,p_turn_claim_hash)",
    )


def immutable_sql(original, replace):
    sql = replace(original, "CREATE FUNCTION", "CREATE OR REPLACE FUNCTION")
    sql = replace(
        sql,
        "'lookup_query_sha256','lookup_portfolio_pin']",
        "'lookup_query_sha256','lookup_portfolio_pin','turn_claim_hash']",
    )
    sql = replace(
        sql,
        "(OLD.portfolio_pin,OLD.media_pin,OLD.portfolio_session_id) IS DISTINCT FROM (NEW.portfolio_pin,NEW.media_pin,NEW.portfolio_session_id)",
        "(OLD.portfolio_pin,OLD.portfolio_session_id) IS DISTINCT FROM (NEW.portfolio_pin,NEW.portfolio_session_id)",
    )
    sql = replace(
        sql,
        "  RETURN NEW;\n END IF;",
        """  IF OLD.media_pin IS DISTINCT FROM NEW.media_pin AND (
   OLD.calls_used<>0 OR OLD.result IS NOT NULL OR OLD.search_refs IS NOT NULL
   OR OLD.media_pin->>'availability' IS DISTINCT FROM 'READY'
   OR OLD.media_pin->>'analysis_id' IS NOT NULL
   OR OLD.media_pin-'analysis_id'-'analysis_sha256' IS DISTINCT FROM NEW.media_pin-'analysis_id'-'analysis_sha256'
   OR NOT EXISTS(SELECT 1 FROM platform.vision_analyses a
    WHERE (a.workspace_id,a.business_id,a.conversation_id,a.client_id,a.session_id)=
      (OLD.workspace_id,OLD.business_id,OLD.conversation_id,OLD.client_id,OLD.portfolio_session_id)
     AND OLD.job_id=nullif(current_setting('asm.job_id',true),'')::uuid
     AND a.turn_claim_hash=sha256(convert_to(concat_ws('|',OLD.id,
       nullif(current_setting('asm.claim_token',true),''),'DISPATCHED'),'UTF8'))
     AND a.id::text=NEW.media_pin->>'analysis_id' AND a.media_pin=OLD.media_pin
     AND a.state='SUCCESS' AND a.applied_at IS NOT NULL AND a.invalidated_at IS NULL
     AND encode(sha256(convert_to((a.completion->'result')::text,'UTF8')),'hex')=NEW.media_pin->>'analysis_sha256')
  ) THEN RAISE EXCEPTION 'immutable portfolio run pin' USING ERRCODE='23514'; END IF;
  RETURN NEW;
 END IF;""",
    )
    return replace(
        sql,
        "  IF (OLD.completion IS NOT NULL",
        """  IF NEW.turn_claim_hash IS DISTINCT FROM OLD.turn_claim_hash AND (
   OLD.turn_claim_hash IS NULL OR NEW.turn_claim_hash IS NULL OR OLD.state<>'RESERVED' OR NEW.state<>'RESERVED'
  ) THEN RAISE EXCEPTION 'immutable vision dispatch' USING ERRCODE='23514'; END IF;
  IF (OLD.completion IS NOT NULL""",
    )


def schema_sql(previous, profile, callers, original, replace):
    definitions = {
        SOURCE: reserve_sql(original[OWNER_RESERVE.removeprefix("platform.")], replace),
        OWNER_RESERVE: OWNER_WRAPPER,
        COMMAND: TURN_COMMAND,
        IMMUTABLE: immutable_sql(original[IMMUTABLE.removeprefix("platform.")], replace),
    }
    new_callers = {
        name: sql.replace(previous.PROFILE, PROFILE).replace("'0055'", "'0056'")
        for name, sql in callers.items()
    }
    rows = []
    for signature, sql in ({previous.PROFILE: profile} | new_callers | definitions).items():
        header, body, _ = sql.split("$$")
        old = re.search(r"\('" + re.escape(signature) + r"',[a-f0-9'\w,]+\),", profile)
        if old is not None:
            profile = replace(profile, old.group(), "")
        allowed = signature in RUNTIME_FUNCTIONS or (
            old is not None and old.group().endswith(",true),")
        )
        language = "plpgsql" if "LANGUAGE plpgsql" in header else "sql"
        volatility = "i" if " IMMUTABLE " in header else "s" if " STABLE " in header else "v"
        definer = str("SECURITY DEFINER" in header).lower()
        rows.append(
            f"('{signature}','{hashlib.sha256(body.encode()).hexdigest()}',"
            f"'{language}',{definer},'{volatility}',{str(allowed).lower()})"
        )
    profile = replace(profile, previous.PROFILE, PROFILE)
    profile = profile.replace(" AS (VALUES ", " AS (VALUES " + ",\n".join(rows) + ",\n", 1)
    profile = replace(profile, "FROM functions)=593", "FROM functions)=596")
    profile = replace(profile, "FROM expected)=592", "FROM expected)=595")
    analyses = re.search(r"\('platform.vision_analyses',ARRAY\[[^\]]+\]::text\[\]\)", profile)
    assert analyses is not None
    marker = analyses.group()
    profile = replace(profile, marker, marker.replace("]::text[]", f",'{VISION_COLUMN}']::text[]"))
    return profile.replace(PREVIOUS_NONFUNCTION, NONFUNCTION).replace("'0055'", "'0056'"), (
        definitions | new_callers
    )


def upgrade():
    op.execute(
        """ALTER TABLE platform.vision_analyses ADD COLUMN turn_claim_hash bytea
          CHECK (turn_claim_hash IS NULL OR
           (source_kind='CLIENT_REFERENCE' AND octet_length(turn_claim_hash)=32))"""
    )
    previous, profile, callers, original, replace = previous_sql()
    profile, definitions = schema_sql(previous, profile, callers, original, replace)
    for sql in (*definitions.values(), profile):
        op.execute(sql)
    for signature in (SOURCE, COMMAND, PROFILE):
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC,asm_runtime")
    for signature in RUNTIME_FUNCTIONS:
        op.execute(f"GRANT EXECUTE ON FUNCTION {signature} TO asm_runtime")


def downgrade():
    _, _, callers, original, replace = previous_sql()
    for sql in callers.values():
        op.execute(sql)
    for signature in (OWNER_RESERVE, IMMUTABLE):
        op.execute(
            replace(
                original[signature.removeprefix("platform.")],
                "CREATE FUNCTION",
                "CREATE OR REPLACE FUNCTION",
            )
        )
    for signature in (PROFILE, COMMAND, SOURCE):
        op.execute(f"DROP FUNCTION {signature}")
    op.execute("ALTER TABLE platform.vision_analyses DROP COLUMN turn_claim_hash")
