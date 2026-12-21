"""Admit an original paid visit confirmation at the synthetic history boundary."""

import hashlib

from alembic import op

revision = "0061"
down_revision = "0060"
branch_labels = None
depends_on = None

PROFILE = "platform.paid_confirmation_context_schema_profile()"
DELIVERY = "platform.paid_hold_delivery_scope(platform.messaging_jobs)"

DELIVERY_SQL = """CREATE OR REPLACE FUNCTION platform.paid_hold_delivery_scope(j platform.messaging_jobs)
    RETURNS app.messages LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
    DECLARE r platform.paid_hold_results%ROWTYPE; a record;
      c app.conversations%ROWTYPE; msg app.messages%ROWTYPE; booking app.appointments%ROWTYPE;
      admission text; context jsonb; recent uuid[];
    BEGIN
      IF current_database() NOT IN ('asm_local','asm_test') OR j.kind<>'SEND_PAID_HOLD_CONFIRMATION'
        THEN RAISE EXCEPTION 'STALE_CLAIM' USING ERRCODE='P2001'; END IF;
      SELECT result.* INTO STRICT r FROM platform.paid_hold_results result JOIN app.outbox_events box
        ON (box.workspace_id,box.id,box.message_id)=(result.workspace_id,result.outbox_id,result.message_id)
        WHERE (box.workspace_id,box.id,box.connection_id,box.kind,box.status)
          =(j.workspace_id,j.outbox_id,j.connection_id,j.kind,'PENDING');
      SELECT h.workspace_id,h.business_id,h.id AS hold_id,h.allocation_id,h.session_id,
        f.client_id,f.conversation_id,j.connection_id,r.control_generation
      INTO STRICT a FROM app.reservation_holds h
      JOIN app.availability_options s ON (s.workspace_id,s.business_id,s.id)=(h.workspace_id,h.business_id,h.option_id)
      JOIN app.availability_offers f ON (f.workspace_id,f.business_id,f.id)=(s.workspace_id,s.business_id,s.offer_id)
      WHERE (h.workspace_id,h.business_id,h.id)=(r.workspace_id,r.business_id,r.hold_id);
      PERFORM 1 FROM app.businesses WHERE (workspace_id,id,status)=(a.workspace_id,a.business_id,'ACTIVE') FOR SHARE;
      IF NOT FOUND THEN RETURN NULL; END IF;
      PERFORM 1 FROM app.channel_connections
        WHERE (workspace_id,business_id,id,status)=(a.workspace_id,a.business_id,a.connection_id,'ACTIVE') FOR SHARE;
      IF NOT FOUND THEN RETURN NULL; END IF;
      PERFORM platform.messaging_lock_billing_workspace(a.workspace_id);
      PERFORM 1 FROM platform.telegram_connection_state
        WHERE (workspace_id,connection_id)=(a.workspace_id,a.connection_id) FOR NO KEY UPDATE;
      SELECT * INTO c FROM app.conversations
        WHERE (workspace_id,business_id,id,client_id,connection_id)
          =(a.workspace_id,a.business_id,a.conversation_id,a.client_id,a.connection_id)
        FOR NO KEY UPDATE;
      IF NOT FOUND OR c.control_mode<>'AI' OR c.control_generation<>a.control_generation
        OR platform.messaging_manual_send_allowed(a.workspace_id) IS NOT TRUE
        THEN RETURN NULL; END IF;

      -- Serialize against cancel/reschedule before authorizing an exact time.
      PERFORM 1 FROM app.scheduling_resources
        WHERE (workspace_id,business_id)=(a.workspace_id,a.business_id) FOR UPDATE;
      SELECT p.* INTO booking FROM app.appointments p JOIN app.resource_allocations l
        ON (l.workspace_id,l.business_id,l.resource_id,l.id,l.session_id)
          =(p.workspace_id,p.business_id,p.resource_id,p.allocation_id,p.session_id)
      WHERE (p.workspace_id,p.business_id,p.id,p.hold_id,p.allocation_id,p.session_id,p.status)
        =(r.workspace_id,r.business_id,r.appointment_id,a.hold_id,a.allocation_id,a.session_id,'CONFIRMED')
        AND l.kind='APPOINTMENT' AND l.released_at IS NULL AND clock_timestamp()<p.visit_start;
      IF NOT FOUND THEN RETURN NULL; END IF;
      SELECT * INTO msg FROM app.messages
        WHERE (workspace_id,id,conversation_id,connection_id,provider_chat_id,direction,content_type)
          =(a.workspace_id,r.message_id,c.id,c.connection_id,c.provider_chat_id,'OUTBOUND','TEXT');
      IF NOT FOUND THEN RETURN NULL; END IF;

      admission:=platform.human_context_admission(a.workspace_id,c.id,NULL);
      IF admission='CURRENT' THEN RETURN msg; END IF;
      IF admission IS DISTINCT FROM 'CONTEXT_COVERAGE_REQUIRED'
        OR platform.pending_telegram_visit_confirmation(j) IS NOT TRUE
        OR msg.version<>1 OR msg.provider_message_id IS NOT NULL
        OR msg.text IS DISTINCT FROM ('Запись подтверждена на '||
          to_char(booking.visit_start AT TIME ZONE booking.timezone,'DD.MM.YYYY HH24:MI')||
          ' ('||booking.timezone||').')
        OR NOT EXISTS(
          SELECT 1 FROM app.payment_checkout_attempts t
          WHERE (t.workspace_id,t.business_id,t.id,t.obligation_id,t.hold_id,t.allocation_id,t.session_id,
                 t.connection_id,t.conversation_id,t.client_id,t.control_generation,t.timezone)
            =(r.workspace_id,r.business_id,r.attempt_id,r.obligation_id,a.hold_id,a.allocation_id,a.session_id,
              c.connection_id,c.id,c.client_id,c.control_generation,booking.timezone)
        )
        THEN RETURN NULL; END IF;

      -- Use the same ordering as the canonical projection and include one more
      -- row to distinguish exactly 17 messages from a history already truncated.
      SELECT array_agg(t.id ORDER BY t.created_at DESC,t.id DESC) INTO recent
        FROM (SELECT m.id,m.created_at FROM app.messages m
          WHERE (m.workspace_id,m.conversation_id)=(c.workspace_id,c.id)
          ORDER BY m.created_at DESC,m.id DESC LIMIT 18) t;
      IF cardinality(recent) IS DISTINCT FROM 17 OR recent[1] IS DISTINCT FROM msg.id
        THEN RETURN NULL; END IF;

      -- Admission reports only the first blocker. A queued inbound can coexist
      -- with the coverage failure and must still prevent the dispatch.
      context:=platform.human_context_projection(a.workspace_id,c.id,clock_timestamp());
      IF (context->>'policy',context->'current_revision'->>'disposition',
          context->>'coverage_status',context->'context_blockers') IS DISTINCT FROM
         ('ON','CANONICAL_SUFFICIENT','CANONICAL_TRUNCATED','["CONTEXT_COVERAGE_REQUIRED"]'::jsonb)
        THEN RETURN NULL; END IF;
      RETURN msg;
    EXCEPTION WHEN SQLSTATE 'P2301' THEN RETURN NULL;
    END $$"""


def previous_sql():
    from pathlib import Path

    from alembic.script import ScriptDirectory

    scripts = op.get_context().script or ScriptDirectory(str(Path(__file__).resolve().parents[1]))
    previous = scripts.get_revision(down_revision).module
    profile, installed = previous.schema_sql(*previous.previous_sql())
    refunds = scripts.get_revision("0042").module
    paid, reconciliation, checkout, _, _ = refunds.dependencies()
    _, paid_delivery = refunds.changed_functions(paid, reconciliation, checkout)
    callers = {name: sql for name, sql in installed.items() if previous.PROFILE in sql}
    return (
        previous.PROFILE,
        profile,
        callers | {DELIVERY: paid_delivery[DELIVERY]},
        checkout.replace,
    )


def body_digest(sql):
    return hashlib.sha256(sql.split("$$")[1].encode()).hexdigest()


def schema_sql(previous_profile, profile, originals, replace):
    previous_digest = body_digest(profile)
    updated = {
        name: sql.replace(previous_profile, PROFILE).replace("'0060'", "'0061'")
        for name, sql in originals.items()
    } | {DELIVERY: DELIVERY_SQL}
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
    profile = replace(profile, "FROM functions)=611", "FROM functions)=612")
    profile = replace(profile, "FROM expected)=610", "FROM expected)=611")
    return profile.replace("'0060'", "'0061'"), updated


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
