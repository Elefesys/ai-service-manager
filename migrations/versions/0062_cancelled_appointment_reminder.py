"""Complete a reminder whose original visit was cancelled before dispatch."""

import hashlib

from alembic import op

revision = "0062"
down_revision = "0061"
branch_labels = None
depends_on = None

PROFILE = "platform.cancelled_appointment_reminder_schema_profile()"

CANCELLED_COMPLETION = """      -- With no stored skip, CANCELLED comes from the check under the
      -- calendar resource lock. Prove the original booking and recipient:
      -- failure to find an active booking can also mean inconsistent data.
      IF p_reason='CANCELLED' AND r.skip_reason IS NULL
        AND r.dispatch_started_at IS NULL AND r.message_id IS NULL
        AND j.outbox_id IS NULL AND j.last_attempt_id IS NULL
        AND EXISTS(
          SELECT 1 FROM app.appointments a
          JOIN app.scheduling_resources s ON (s.workspace_id,s.business_id,s.id)
            =(a.workspace_id,a.business_id,a.resource_id)
          JOIN app.resource_allocations l
            ON (l.workspace_id,l.business_id,l.resource_id,l.id,l.session_id)
              =(a.workspace_id,a.business_id,a.resource_id,a.allocation_id,a.session_id)
          CROSS JOIN LATERAL platform.appointment_reminder_recipient(a) c
          WHERE (a.workspace_id,a.business_id,a.id,a.session_id,a.allocation_id,a.status,a.visit_start,a.timezone)
            =(r.workspace_id,r.business_id,r.appointment_id,r.session_id,r.allocation_id,'CANCELLED',r.visit_start,r.timezone)
            AND l.kind='APPOINTMENT' AND l.release_reason='RELEASED' AND l.released_at=a.cancelled_at
            AND (c.workspace_id,c.business_id,c.id,c.client_id,c.identity_id,c.connection_id,c.provider_chat_id)
              =(r.workspace_id,r.business_id,r.conversation_id,r.client_id,r.identity_id,r.connection_id,r.chat_id)
        )
      THEN
        PERFORM platform.messaging_guard(j.id,j.claim_token);
        UPDATE platform.messaging_jobs SET status='SUCCEEDED',error_code=NULL,claim_token=NULL,
          lease_until=NULL,worker_id=NULL,completed_at=clock_timestamp(),version=version+1,
          telegram_probe_claim=NULL,telegram_probe_generation=NULL,telegram_probe_version=NULL
        WHERE (workspace_id,id,kind,status,claim_token)
          =(j.workspace_id,j.id,'SEND_APPOINTMENT_REMINDER','RUNNING',j.claim_token);
      ELSE
        PERFORM platform.messaging_reschedule(j.id,'NOT_ALLOWED',false);
      END IF;
      -- The result describes send admission; the job above records the completed check.
"""


def previous_sql():
    from pathlib import Path

    from alembic.script import ScriptDirectory

    scripts = op.get_context().script or ScriptDirectory(str(Path(__file__).resolve().parents[1]))
    previous = scripts.get_revision(down_revision).module
    inputs = previous.previous_sql()
    profile, installed = previous.schema_sql(*inputs)
    reminder = scripts.get_revision("0045").module
    policy = scripts.get_revision("0046").module
    followup = scripts.get_revision("0047").module
    replace = inputs[-1]
    original = followup.changed_functions(
        policy, reminder, {policy.REJECT: policy.HELPERS[policy.REJECT]}, replace
    )
    callers = {name: sql for name, sql in installed.items() if previous.PROFILE in sql}
    return previous.PROFILE, profile, callers | original, replace


def body_digest(sql):
    return hashlib.sha256(sql.split("$$")[1].encode()).hexdigest()


def schema_sql(previous_profile, profile, originals, replace):
    previous_digest = body_digest(profile)
    updated = {
        name: (
            sql.replace(previous_profile, PROFILE).replace("'0061'", "'0062'")
            if previous_profile in sql
            else replace(
                sql,
                "      PERFORM platform.messaging_reschedule(j.id,'NOT_ALLOWED',false);\n",
                CANCELLED_COMPLETION,
            )
        )
        for name, sql in originals.items()
    }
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
    profile = replace(profile, "FROM functions)=612", "FROM functions)=613")
    profile = replace(profile, "FROM expected)=611", "FROM expected)=612")
    return profile.replace("'0061'", "'0062'"), updated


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
