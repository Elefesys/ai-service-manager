"""Route a claimed HUMAN ingress turn to the existing M3 consumer."""

import hashlib

from alembic import op

revision = "0063"
down_revision = "0062"
branch_labels = None
depends_on = None

PROFILE = "platform.human_turn_routing_schema_profile()"
CLAIM = "platform.messaging_claim(text,timestamptz,timestamptz,uuid)"
CLAIM_RESULT = (
    "          RETURN jsonb_build_object('step','CLAIMED','scan_until',cutoff,'at',pos,"
    "'id',j.id,'claim',platform.messaging_job_json(j));"
)


def previous_sql():
    from pathlib import Path

    from alembic.script import ScriptDirectory

    scripts = op.get_context().script or ScriptDirectory(str(Path(__file__).resolve().parents[1]))
    previous = scripts.get_revision(down_revision).module
    profile, installed = previous.schema_sql(*previous.previous_sql())
    reminder_routes = scripts.get_revision("0050").module
    _, _, _, functions, replace = reminder_routes.previous_sql()
    claim = reminder_routes.claim_confirmation(functions[CLAIM], replace)
    callers = {name: sql for name, sql in installed.items() if previous.PROFILE in sql}
    return previous.PROFILE, profile, callers | {CLAIM: claim}, replace


def body_digest(sql):
    return hashlib.sha256(sql.split("$$")[1].encode()).hexdigest()


def schema_sql(previous_profile, profile, originals, replace):
    previous_digest = body_digest(profile)
    updated = {
        name: sql.replace(previous_profile, PROFILE).replace("'0062'", "'0063'")
        for name, sql in originals.items()
    }
    updated[CLAIM] = replace(
        originals[CLAIM],
        CLAIM_RESULT,
        CLAIM_RESULT.removesuffix(";")
        + """
            -- Preflight holds the Turn lock. This hint selects a worker branch;
            -- it neither changes the claim payload nor admits a turn action.
            || CASE WHEN j.kind='PROCESS_TURN' AND j.step='TEST_CONSUME'
                AND (t.workspace_id,t.connection_id,t.id,t.revision)
                  =(j.workspace_id,j.connection_id,j.turn_id,j.turn_revision)
                AND t.ingress_control_mode='HUMAN' AND t.activation_fence_seq IS NULL
              THEN jsonb_build_object('human_ingress',true) ELSE '{}'::jsonb END;""",
    )
    for signature, sql in updated.items():
        profile = replace(
            profile,
            f"('{signature}','{body_digest(originals[signature])}',",
            f"('{signature}','{body_digest(sql)}',",
        )
    profile = replace(profile, previous_profile, PROFILE)
    expected_rows = (
        "WITH expected(signature,body_hash,language,security_definer,volatility,runtime_execute) "
        "AS (VALUES "
    )
    profile = replace(
        profile,
        expected_rows,
        expected_rows + f"('{previous_profile}','{previous_digest}','sql',true,'s',false),\n",
    )
    profile = replace(profile, "FROM functions)=613", "FROM functions)=614")
    profile = replace(profile, "FROM expected)=612", "FROM expected)=613")
    return profile.replace("'0062'", "'0063'"), updated


def upgrade():
    profile, updated = schema_sql(*previous_sql())
    for sql in (*updated.values(), profile):
        op.execute(sql)
    op.execute(f"REVOKE ALL ON FUNCTION {PROFILE} FROM PUBLIC,asm_runtime")


def downgrade():
    _, _, originals, _ = previous_sql()
    for sql in originals.values():
        op.execute(sql)
    op.execute(f"DROP FUNCTION {PROFILE}")
