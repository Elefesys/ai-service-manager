"""Complete a client follow-up when its delivered question has been answered."""

import hashlib

from alembic import op

revision = "0065"
down_revision = "0064"
branch_labels = None
depends_on = None

PROFILE = "platform.replied_client_followup_schema_profile()"

REPLIED_COMPLETION = """      -- With no stored skip, the block check proved the original question,
      -- session and policy under the conversation lock. A later outbound can
      -- also yield REPLIED, so require a new, processed inbound from this client.
      IF p_reason='REPLIED' AND f.skip_reason IS NULL
        AND f.dispatch_started_at IS NULL AND f.message_id IS NULL
        AND j.outbox_id IS NULL AND j.last_attempt_id IS NULL
        AND EXISTS(
          SELECT 1 FROM app.conversations c
          JOIN app.client_identities x ON (x.workspace_id,x.id,x.client_id)
            =(c.workspace_id,c.identity_id,c.client_id)
          JOIN app.messages m ON (m.workspace_id,m.conversation_id,m.connection_id,m.provider_chat_id)
            =(c.workspace_id,c.id,c.connection_id,c.provider_chat_id)
          JOIN platform.inbox_events i ON (i.workspace_id,i.message_id,i.connection_id,i.provider)
            =(m.workspace_id,m.id,m.connection_id,x.provider)
          WHERE (c.workspace_id,c.business_id,c.id,c.client_id,c.connection_id,c.provider_chat_id)
            =(f.workspace_id,f.business_id,f.conversation_id,f.client_id,f.connection_id,f.chat_id)
            AND m.direction='INBOUND' AND m.created_at>f.sent_at AND i.received_at>f.sent_at
            -- Telegram's event timestamp is precise to a second.
            AND m.occurred_at>=date_trunc('second',f.sent_at)
            AND (i.status,i.result_code,i.normalized_event->>'kind')
              =('PROCESSED','PROCESSED','CLIENT_MESSAGE')
            AND (i.normalized_event->>'chat_id',i.normalized_event->>'message_id',i.normalized_event->>'sender_id')
              =(m.provider_chat_id,m.provider_message_id,x.external_user_id)
        )
      THEN
        PERFORM platform.messaging_guard(j.id,j.claim_token);
        UPDATE platform.messaging_jobs SET status='SUCCEEDED',error_code=NULL,claim_token=NULL,
          lease_until=NULL,worker_id=NULL,completed_at=clock_timestamp(),version=version+1,
          telegram_probe_claim=NULL,telegram_probe_generation=NULL,telegram_probe_version=NULL
        WHERE (workspace_id,id,kind,status,claim_token)
          =(j.workspace_id,j.id,'SEND_CLIENT_QUESTION_FOLLOWUP','RUNNING',j.claim_token);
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
    followup = scripts.get_revision("0047").module
    reject = followup.FUNCTIONS[followup.REJECT].replace(
        "CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1
    )
    callers = {name: sql for name, sql in installed.items() if previous.PROFILE in sql}
    return previous.PROFILE, profile, callers | {followup.REJECT: reject}, inputs[-1]


def body_digest(sql):
    return hashlib.sha256(sql.split("$$")[1].encode()).hexdigest()


def schema_sql(previous_profile, profile, originals, replace):
    previous_digest = body_digest(profile)
    updated = {
        name: (
            sql.replace(previous_profile, PROFILE).replace("'0064'", "'0065'")
            if previous_profile in sql
            else replace(
                sql,
                "      PERFORM platform.messaging_reschedule(j.id,'NOT_ALLOWED',false);\n",
                REPLIED_COMPLETION,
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
    profile = replace(profile, "FROM functions)=615", "FROM functions)=616")
    profile = replace(profile, "FROM expected)=614", "FROM expected)=615")
    return profile.replace("'0064'", "'0065'"), updated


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
