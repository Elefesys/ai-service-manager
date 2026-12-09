"""Read business-scoped AI usage from existing recorded provider facts."""

import hashlib
import re

from alembic import op

revision = "0052"
down_revision = "0051"
branch_labels = None
depends_on = None

PROFILE = "platform.owner_ai_usage_schema_profile()"
USAGE = "platform.owner_ai_usage(uuid,timestamptz,timestamptz)"

OWNER_AI_USAGE = r"""CREATE FUNCTION platform.owner_ai_usage(p_business uuid,p_from timestamptz,p_to timestamptz)
    RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE ws uuid:=app.current_workspace_id();
      actor uuid:=nullif(current_setting('asm.actor_id',true),'')::uuid;
    BEGIN
      PERFORM platform.turn_require_isolation();
      IF ws IS NULL OR platform.messaging_lock_owner(ws,actor) IS NOT TRUE
        THEN RAISE EXCEPTION 'ACCESS_DENIED' USING ERRCODE='P3101'; END IF;
      IF p_business IS NULL OR p_from IS NULL OR p_to IS NULL
        OR NOT isfinite(p_from) OR NOT isfinite(p_to) OR p_from>=p_to
        THEN RAISE EXCEPTION 'INVALID_INPUT' USING ERRCODE='P3101'; END IF;
      PERFORM 1 FROM app.businesses WHERE (workspace_id,id,status)=(ws,p_business,'ACTIVE') FOR SHARE;
      IF NOT FOUND THEN RAISE EXCEPTION 'NOT_FOUND' USING ERRCODE='P3101'; END IF;
      RETURN (
        WITH sources(kind,source,ordinal) AS (VALUES
          ('DIALOGUE','AI_PROVIDER_CALLS',1),
          ('VISION','VISION_ANALYSES',2),
          ('EMBEDDING','KNOWLEDGE_EMBEDDING_CALLS',3)
        ), facts AS (
          SELECT 'DIALOGUE' AS kind,c.completed_at,c.completion->'cost' AS cost,
            c.completion->>'kind' IN ('OUTPUT','TOOLS','REFUSAL','TRUNCATED') AS received
          FROM platform.ai_runs r JOIN platform.ai_provider_calls c
            ON (c.workspace_id,c.run_id)=(r.workspace_id,r.id)
          WHERE (r.workspace_id,r.business_id)=(ws,p_business)
            AND coalesce(c.completed_at,c.reserved_at)>=p_from
            AND coalesce(c.completed_at,c.reserved_at)<p_to
          UNION ALL
          SELECT 'VISION',a.completed_at,a.completion->'cost',
            a.completion->>'kind'='SUCCESS' OR a.completion->>'request_id' IS NOT NULL
            -- Vision stores the token pair before validating usage details.
            -- COST_UNKNOWN indicates the response passed those checks.
            OR (a.completion->>'kind'='ERROR' AND a.completion->>'error_code'='COST_UNKNOWN'
              AND jsonb_typeof(a.completion#>'{usage,input_tokens}')='number'
              AND a.completion#>>'{usage,input_tokens}' ~ '^[1-9][0-9]{0,5}$'
              AND a.completion#>'{usage,input_tokens}'<='128000'::jsonb
              AND jsonb_typeof(a.completion#>'{usage,output_tokens}')='number'
              AND a.completion#>>'{usage,output_tokens}' ~ '^[1-9][0-9]{0,2}$'
              AND a.completion#>'{usage,output_tokens}'<='512'::jsonb)
          FROM platform.vision_analyses a
          WHERE (a.workspace_id,a.business_id)=(ws,p_business)
            AND coalesce(a.completed_at,a.reserved_at)>=p_from
            AND coalesce(a.completed_at,a.reserved_at)<p_to
          UNION ALL
          SELECT 'EMBEDDING',e.completed_at,e.outcome->'cost',
            e.outcome->>'kind'='SUCCESS' OR e.outcome->>'request_id' IS NOT NULL
            -- The raw embedding usage is copied before validation. COST_LIMIT
            -- indicates that the adapter accepted the token fields and checked the price.
            OR (e.outcome->>'error_code'='COST_LIMIT'
              AND jsonb_typeof(e.outcome#>'{usage,prompt_tokens}')='number'
              AND jsonb_typeof(e.outcome#>'{usage,total_tokens}')='number'
              AND e.outcome#>>'{usage,prompt_tokens}' ~ '^[1-9][0-9]{0,3}$'
              AND e.outcome#>>'{usage,total_tokens}'=e.outcome#>>'{usage,prompt_tokens}'
              AND e.outcome#>'{usage,prompt_tokens}'<=to_jsonb(least(8192,e.token_ceiling))
              AND e.outcome->>'completion_tokens_state' IN ('NOT_APPLICABLE','ZERO'))
          FROM platform.knowledge_embedding_calls e
          WHERE (e.workspace_id,e.business_id)=(ws,p_business)
            AND coalesce(e.completed_at,e.reserved_at)>=p_from
            AND coalesce(e.completed_at,e.reserved_at)<p_to
        ), metered AS (
          SELECT kind,completed_at,received,cost->>'currency' AS currency,cost->>'amount' AS amount,
            CASE WHEN cost->>'status' IN ('CONFIRMED','ESTIMATE')
              AND cost->>'currency' ~ '^[A-Z]{3}$'
              AND cost->>'amount' ~ '^[0-9]{1,9}([.][0-9]{1,9})?$'
              THEN cost->>'status' ELSE 'UNKNOWN' END AS status
          FROM facts
        ), classified AS (
          SELECT kind,currency,amount,status,
            CASE WHEN completed_at IS NULL THEN 'PENDING'
              WHEN received OR (kind IN ('VISION','EMBEDDING') AND status='CONFIRMED') THEN 'OBSERVED'
              ELSE 'UNVERIFIED' END AS observation
          FROM metered
        ), counts AS (
          SELECT kind,count(*) FILTER (WHERE observation='OBSERVED') AS observed_calls,
            count(*) FILTER (WHERE observation='OBSERVED' AND status='UNKNOWN') AS unknown_cost_calls,
            count(*) FILTER (WHERE observation='PENDING') AS pending_reservations,
            count(*) FILTER (WHERE observation='UNVERIFIED') AS unverified_attempts
          FROM classified GROUP BY ROLLUP (kind)
        ), costs AS (
          SELECT status,currency,sum(amount::numeric)::text AS amount,count(*) AS calls
          FROM classified WHERE observation='OBSERVED' AND status<>'UNKNOWN'
          GROUP BY status,currency
        )
        SELECT jsonb_build_object(
          'workspace_id',ws,'business_id',p_business,'period',jsonb_build_object('from',p_from,'to',p_to),
          'generated_at',clock_timestamp(),'source','POSTGRESQL',
          'observed_calls',total.observed_calls,'unknown_cost_calls',total.unknown_cost_calls,
          'pending_reservations',total.pending_reservations,'unverified_attempts',total.unverified_attempts,
          'coverage',(SELECT jsonb_agg(jsonb_build_object(
            'kind',s.kind,'source',s.source,'observed_calls',coalesce(c.observed_calls,0),
            'unknown_cost_calls',coalesce(c.unknown_cost_calls,0),
            'pending_reservations',coalesce(c.pending_reservations,0),
            'unverified_attempts',coalesce(c.unverified_attempts,0)) ORDER BY s.ordinal)
            FROM sources s LEFT JOIN counts c USING(kind)),
          'costs',(SELECT coalesce(jsonb_agg(jsonb_build_object('status',status,'currency',currency,
            'amount',amount,'calls',calls) ORDER BY status,currency),'[]'::jsonb) FROM costs))
        FROM counts total WHERE total.kind IS NULL
      );
    END $$"""


def previous_sql():
    from pathlib import Path

    from alembic.script import ScriptDirectory

    scripts = op.get_context().script or ScriptDirectory(str(Path(__file__).resolve().parents[1]))
    previous = scripts.get_revision(down_revision).module
    prior, profile, callers, tasks, payment, replace = previous.previous_sql()
    definitions = {
        previous.PAYMENT_TASKS: previous.payment_expiry(payment, replace),
        previous.EXPIRY_TASKS: previous.expiry_tasks(tasks, replace),
        previous.LEGACY_TASKS: previous.LEGACY_WRAPPER,
    }
    profile, callers = previous.schema_sql(prior, profile, callers, definitions, replace)
    return previous, profile, callers, replace


def schema_sql(previous, profile, callers, replace):
    new_callers = {
        name: sql.replace(previous.PROFILE, PROFILE).replace("'0051'", "'0052'")
        for name, sql in callers.items()
    }
    rows = []
    for signature, sql in (
        {USAGE: OWNER_AI_USAGE, previous.PROFILE: profile} | new_callers
    ).items():
        header, body, _ = sql.split("$$")
        previous_row = re.search(r"\('" + re.escape(signature) + r"',[a-f0-9'\w,]+\),", profile)
        if previous_row is not None:
            profile = replace(profile, previous_row.group(), "")
        else:
            assert signature in (previous.PROFILE, USAGE), signature
        allowed = signature == USAGE or (
            previous_row is not None and previous_row.group().endswith(",true),")
        )
        language = "plpgsql" if "LANGUAGE plpgsql" in header else "sql"
        rows.append(
            f"('{signature}','{hashlib.sha256(body.encode()).hexdigest()}',"
            f"'{language}',{str('SECURITY DEFINER' in header).lower()},"
            f"'{('s' if ' STABLE ' in header else 'v')}',{str(allowed).lower()})"
        )
    profile = replace(profile, previous.PROFILE, PROFILE)
    profile = profile.replace(" AS (VALUES ", " AS (VALUES " + ",\n".join(rows) + ",\n", 1)
    profile = replace(profile, "FROM functions)=558", "FROM functions)=560")
    profile = replace(profile, "FROM expected)=557", "FROM expected)=559")
    return profile.replace("'0051'", "'0052'"), new_callers


def upgrade():
    previous, profile, callers, replace = previous_sql()
    profile, new_callers = schema_sql(previous, profile, callers, replace)
    for sql in (OWNER_AI_USAGE, *new_callers.values(), profile):
        op.execute(sql)
    op.execute(f"REVOKE ALL ON FUNCTION {USAGE} FROM PUBLIC,asm_runtime")
    op.execute(f"GRANT EXECUTE ON FUNCTION {USAGE} TO asm_runtime")
    op.execute(f"REVOKE ALL ON FUNCTION {PROFILE} FROM PUBLIC,asm_runtime")


def downgrade():
    _, _, callers, _ = previous_sql()
    for sql in callers.values():
        op.execute(sql)
    op.execute(f"DROP FUNCTION {PROFILE}")
    op.execute(f"DROP FUNCTION {USAGE}")
