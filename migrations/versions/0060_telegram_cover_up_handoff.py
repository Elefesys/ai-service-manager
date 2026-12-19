"""Commit a caption-backed Telegram v9 cover-up handoff in synthetic TEST."""

import hashlib
import re

from alembic import op

revision = "0060"
down_revision = "0059"
branch_labels = None
depends_on = None

PROFILE = "platform.telegram_cover_up_handoff_schema_profile()"
OBSERVE = "platform.telegram_intake_observe(platform.messaging_jobs,platform.ai_runs,jsonb)"

REQUEST_CHECK = """  OR platform.service_intent_result_valid(p->'result') IS NOT TRUE
  OR p->'result'->'intents'->0->>'name' IS DISTINCT FROM 'prepare_service_request'
  OR p->'result'->'intents'->1 IS NOT NULL"""

REQUEST_OBSERVE_SQL = """CREATE OR REPLACE FUNCTION platform.telegram_service_request_observe(
 j platform.messaging_jobs,r platform.ai_runs,p jsonb
) RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN
 IF platform.service_intent_result_valid(p->'result') IS NOT TRUE
  OR p->'result'->'intents'->0->>'name' IS DISTINCT FROM 'prepare_service_request'
  OR p->'result'->'intents'->1 IS NOT NULL THEN
  RAISE EXCEPTION 'NOT_ALLOWED' USING ERRCODE='P2001';
 END IF;
 RETURN platform.telegram_intake_observe(j,r,p);
END $$"""


def previous_sql():
    from pathlib import Path

    from alembic.script import ScriptDirectory

    scripts = op.get_context().script or ScriptDirectory(str(Path(__file__).resolve().parents[1]))
    previous = scripts.get_revision(down_revision).module
    before_previous, profile, callers, original, replace = previous.previous_sql()
    profile, installed = previous.schema_sql(before_previous, profile, callers, original, replace)
    service_request = scripts.get_revision("0057").module
    profile_args = service_request.previous_sql()
    _, service_request_functions = service_request.schema_sql(*profile_args)
    originals = {
        signature: service_request_functions[signature].replace(
            "CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1
        )
        for signature in (service_request.OBSERVE, service_request.RUNTIME, service_request.APPLY)
    }
    return (
        previous.PROFILE,
        profile,
        {name: installed[name] for name in callers},
        originals,
        replace,
    )


def runtime_sql(sql, replace):
    sql = replace(
        sql,
        "rights_status text;",
        "rights_status text; handoff jsonb; handoff_projection jsonb;",
    )
    sql = replace(
        sql,
        """        ELSIF p_op IN ('COMMIT','TELEGRAM_PREPARE_SERVICE_REQUEST') THEN
          IF p_op='TELEGRAM_PREPARE_SERVICE_REQUEST' THEN
            rights_status:=platform.telegram_service_request_observe(j,r,p);
            IF rights_status IS DISTINCT FROM 'OBSERVED' THEN""",
        """        ELSIF p_op IN ('COMMIT','TELEGRAM_PREPARE_SERVICE_REQUEST','TELEGRAM_COVER_UP_HANDOFF') THEN
          IF p_op='TELEGRAM_COVER_UP_HANDOFF' THEN
            handoff:=p->'result';
            IF platform.material_object(handoff,ARRAY['kind','text','reason','intake']) IS NOT TRUE
              OR handoff->>'kind' IS DISTINCT FROM 'handoff'
              OR handoff->'text' IS DISTINCT FROM 'null'::jsonb
              OR handoff->'intake'->>'category' IS DISTINCT FROM 'COVER_UP'
              OR platform.intake_result_valid(handoff) IS NOT TRUE THEN
              RAISE EXCEPTION 'NOT_ALLOWED' USING ERRCODE='P2001';
            END IF;
            rights_status:=platform.telegram_intake_observe(j,r,p);
          ELSIF p_op='TELEGRAM_PREPARE_SERVICE_REQUEST' THEN
            rights_status:=platform.telegram_service_request_observe(j,r,p);
          END IF;
          IF p_op<>'COMMIT' THEN
            IF rights_status IS DISTINCT FROM 'OBSERVED' THEN""",
    )
    sql = replace(
        sql,
        """          -- Telegram v9 may commit only the canonical reply produced by FINISH""",
        """          IF p_op='TELEGRAM_COVER_UP_HANDOFF' THEN
            -- The photo and a client-stated fact from its current caption must
            -- both belong to this Turn. Applying intake then verifies the quote
            -- and value of every submitted fact against the scoped sources.
            IF r.media_pin->>'availability' IS DISTINCT FROM 'READY'
              OR platform.portfolio_runtime_current(r) IS NOT TRUE
              OR r.intake_pin IS DISTINCT FROM platform.intake_runtime_pin(
                r.workspace_id,r.business_id,r.conversation_id,r.client_id)
              OR NOT EXISTS(
                SELECT 1 FROM jsonb_array_elements(handoff->'intake'->'facts') fact
                JOIN jsonb_array_elements(platform.intake_turn_sources(r.snapshot,
                  platform.intake_sources(r.workspace_id,r.business_id,r.conversation_id,r.client_id))) caption
                  ON (caption->>'message_id',caption->>'source_version')
                    =(fact->'source'->>'message_id',fact->'source'->>'source_version')
                WHERE fact->>'status'='client-stated' AND caption->>'message_id'=r.media_pin->>'message_id'
              ) THEN RAISE EXCEPTION 'AI_STALE' USING ERRCODE='P2001'; END IF;
          END IF;
          -- Telegram v9 may commit only the canonical reply produced by FINISH""",
    )
    return replace(
        sql,
        """            PERFORM platform.intake_apply(r,p->'result'->'intake');
          END IF;
          UPDATE platform.ai_runs SET intake_pin=""",
        """            PERFORM platform.intake_apply(r,p->'result'->'intake');
          END IF;
          IF p_op='TELEGRAM_COVER_UP_HANDOFF' THEN
            handoff_projection:=platform.intake_project(r.workspace_id,r.business_id,r.conversation_id,r.client_id);
            IF (handoff_projection->>'category',handoff_projection->>'status',handoff_projection->>'question')
              IS DISTINCT FROM ('COVER_UP','OWNER_HANDOFF',handoff->>'reason') THEN
              RAISE EXCEPTION 'NOT_ALLOWED' USING ERRCODE='P2001';
            END IF;
          END IF;
          UPDATE platform.ai_runs SET intake_pin=""",
    )


def apply_sql(sql, replace):
    return replace(
        sql.replace("telegram_request", "telegram_intake"),
        " IF r.config->>'prompt_revision'='conversation_v9' AND p->>'category'='NEW_TATTOO'",
        """ IF r.config->>'prompt_revision'='conversation_v9'
  AND (p->>'category'='NEW_TATTOO' OR (
    p->>'category'='COVER_UP' AND p_draft.id IS NULL AND p_reset IS FALSE
  ))""",
    )


def schema_sql(previous_profile, profile, callers, originals, replace):
    request, runtime, apply = originals
    shared = replace(originals[request], "\n" + REQUEST_CHECK, "")
    shared = replace(
        shared,
        "CREATE OR REPLACE FUNCTION platform.telegram_service_request_observe",
        "CREATE FUNCTION platform.telegram_intake_observe",
    )
    definitions = {
        OBSERVE: shared,
        request: REQUEST_OBSERVE_SQL,
        runtime: runtime_sql(originals[runtime], replace),
        apply: apply_sql(originals[apply], replace),
    }
    new_callers = {
        name: sql.replace(previous_profile, PROFILE).replace("'0059'", "'0060'")
        for name, sql in callers.items()
    }
    rows = []
    for signature, sql in ({previous_profile: profile} | new_callers | definitions).items():
        header, body, _ = sql.split("$$")
        prior = re.search(r"\('" + re.escape(signature) + r"',[a-f0-9'\w,]+\),", profile)
        if prior is not None:
            if signature in originals:
                digest = hashlib.sha256(originals[signature].split("$$")[1].encode()).hexdigest()
                assert digest in prior[0], signature
            profile = replace(profile, prior[0], "")
        language = "plpgsql" if "LANGUAGE plpgsql" in header else "sql"
        definer = str("SECURITY DEFINER" in header).lower()
        volatility = "i" if " IMMUTABLE " in header else "s" if " STABLE " in header else "v"
        allowed = str(prior is not None and prior[0].endswith(",true),")).lower()
        digest = hashlib.sha256(body.encode()).hexdigest()
        rows.append(f"('{signature}','{digest}','{language}',{definer},'{volatility}',{allowed})")
    profile = replace(profile, previous_profile, PROFILE)
    profile = profile.replace(" AS (VALUES ", " AS (VALUES " + ",\n".join(rows) + ",\n", 1)
    profile = replace(profile, "FROM functions)=609", "FROM functions)=611")
    profile = replace(profile, "FROM expected)=608", "FROM expected)=610")
    return profile.replace("'0059'", "'0060'"), definitions | new_callers


def upgrade():
    profile, definitions = schema_sql(*previous_sql())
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
