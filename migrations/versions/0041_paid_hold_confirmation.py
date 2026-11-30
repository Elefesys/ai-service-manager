"""Apply a verified prepayment to its original hold and queue the committed result."""

import hashlib
import re

from alembic import op

revision = "0041"
down_revision = "0040"
branch_labels = None
depends_on = None

PROFILE = "platform.paid_hold_schema_profile()"
NONFUNCTION = "ae192e49e767021de646770a259b14aee78081f75aa7dcb4e1e418dee9f14571"
RESULTS = "platform.paid_hold_results"
APPLY_KIND = "APPLY_PAID_HOLD"
SEND_KIND = "SEND_PAID_HOLD_CONFIRMATION"
NET = "platform.paid_hold_net(app.payment_checkout_attempts)"
QUEUE = "platform.paid_hold_queue(app.payment_movements)"
MOVEMENT_TRIGGER = "platform.paid_hold_movement_recorded()"
PROBLEM = "platform.scheduling_paid_hold_problem(app.payment_checkout_attempts,app.reservation_holds,app.availability_options,uuid,timestamptz)"
CONVERT = "platform.scheduling_convert_hold(app.reservation_holds,app.availability_options,text,timestamptz)"
APPLY = "platform.scheduling_apply_paid_hold(uuid,uuid)"
DELIVERY = "platform.paid_hold_delivery_scope(platform.messaging_jobs)"
PROBE = "platform.paid_hold_send_probe(uuid,uuid)"
SEND = "platform.paid_hold_send_begin(uuid,uuid,bigint,bigint,jsonb)"
REVIEWS = "platform.payment_reconciliation_reviews_owner(uuid,uuid)"

TABLE_SQL = r"""CREATE TABLE platform.paid_hold_results (
      workspace_id uuid NOT NULL, business_id uuid NOT NULL,
      id uuid NOT NULL DEFAULT uuidv7(),
      hold_id uuid NOT NULL, obligation_id uuid NOT NULL, attempt_id uuid NOT NULL,
      appointment_id uuid, message_id uuid, outbox_id uuid,
      issue text CHECK(issue IN ('HOLD_EXPIRED','HOLD_RELEASED','AGREEMENT_CHANGED','CALENDAR_CONFLICT')),
      credited_minor bigint NOT NULL CHECK(credited_minor>0),
      PRIMARY KEY(workspace_id,business_id,hold_id),
      UNIQUE(id), UNIQUE(workspace_id,message_id), UNIQUE(workspace_id,outbox_id),
      FOREIGN KEY(workspace_id,business_id,hold_id)
        REFERENCES app.reservation_holds(workspace_id,business_id,id),
      FOREIGN KEY(workspace_id,business_id,obligation_id)
        REFERENCES app.payment_obligations(workspace_id,business_id,id),
      FOREIGN KEY(workspace_id,business_id,attempt_id)
        REFERENCES app.payment_checkout_attempts(workspace_id,business_id,id),
      FOREIGN KEY(workspace_id,business_id,appointment_id)
        REFERENCES app.appointments(workspace_id,business_id,id),
      FOREIGN KEY(workspace_id,outbox_id,message_id)
        REFERENCES app.outbox_events(workspace_id,id,message_id) DEFERRABLE INITIALLY DEFERRED,
      CHECK((issue IS NULL AND appointment_id IS NOT NULL AND message_id IS NOT NULL AND outbox_id IS NOT NULL)
        OR (issue IS NOT NULL AND appointment_id IS NULL AND message_id IS NULL AND outbox_id IS NULL))
    )"""

FUNCTIONS = {
    NET: r"""CREATE FUNCTION platform.paid_hold_net(a app.payment_checkout_attempts)
    RETURNS numeric LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
      SELECT coalesce(sum(CASE WHEN m.kind='PAYMENT' THEN m.amount_minor ELSE -m.amount_minor END),0)
      FROM app.payment_checkout_attempts p JOIN app.payment_movements m
        ON (m.workspace_id,m.business_id,m.attempt_id,m.shop_id)=(p.workspace_id,p.business_id,p.id,p.shop_id)
      WHERE (p.workspace_id,p.business_id,p.obligation_id,p.hold_id)
        =(a.workspace_id,a.business_id,a.obligation_id,a.hold_id)
        AND m.credited AND m.currency=a.currency
    $$""",
    QUEUE: r"""CREATE FUNCTION platform.paid_hold_queue(m app.payment_movements)
    RETURNS void LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
    DECLARE a app.payment_checkout_attempts%ROWTYPE; owed bigint;
    BEGIN
      IF NOT m.credited THEN RETURN; END IF;
      SELECT * INTO STRICT a FROM app.payment_checkout_attempts
        WHERE (workspace_id,business_id,id,shop_id)=(m.workspace_id,m.business_id,m.attempt_id,m.shop_id);
      -- Serialize all credited movements with application, including a refund
      -- that might reduce coverage while the calendar job awaits the resource.
      SELECT amount_minor INTO STRICT owed FROM app.payment_obligations
        WHERE (workspace_id,business_id,id)=(a.workspace_id,a.business_id,a.obligation_id)
        FOR NO KEY UPDATE;
      IF m.kind='PAYMENT' AND platform.paid_hold_net(a)>=owed AND NOT EXISTS(
        SELECT 1 FROM platform.paid_hold_results r
        WHERE (r.workspace_id,r.business_id,r.hold_id)=(a.workspace_id,a.business_id,a.hold_id)
      ) THEN
        INSERT INTO platform.messaging_jobs(workspace_id,id,connection_id,kind,correlation_id)
          VALUES(a.workspace_id,m.id,a.connection_id,'APPLY_PAID_HOLD',m.id)
          ON CONFLICT(id) DO NOTHING;
      END IF;
    END $$""",
    MOVEMENT_TRIGGER: r"""CREATE FUNCTION platform.paid_hold_movement_recorded()
    RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
    BEGIN
      PERFORM platform.paid_hold_queue(NEW);
      RETURN NEW;
    END $$""",
    PROBLEM: r"""CREATE FUNCTION platform.scheduling_paid_hold_problem(
      a app.payment_checkout_attempts,h app.reservation_holds,slot app.availability_options,
      resource uuid,moment timestamptz
    ) RETURNS text LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
    BEGIN
      IF h.expires_at<=moment THEN RETURN 'HOLD_EXPIRED'; END IF;
      IF h.resource_id IS DISTINCT FROM resource OR slot.busy_start<moment
        OR NOT EXISTS(
          SELECT 1 FROM app.resource_allocations l
          WHERE (l.workspace_id,l.business_id,l.resource_id,l.id,l.session_id,l.kind,l.occupied)
            =(h.workspace_id,h.business_id,h.resource_id,h.allocation_id,h.session_id,
              'HOLD',tstzrange(slot.busy_start,slot.busy_end,'[)'))
            AND l.released_at IS NULL
        ) THEN RETURN 'HOLD_RELEASED'; END IF;
      IF EXISTS(
        SELECT 1 FROM app.resource_allocations l
        WHERE (l.workspace_id,l.business_id,l.resource_id)=(h.workspace_id,h.business_id,h.resource_id)
          AND l.id<>h.allocation_id AND l.released_at IS NULL
          AND l.occupied && tstzrange(slot.busy_start,slot.busy_end,'[)')
      ) THEN RETURN 'CALENDAR_CONFLICT'; END IF;
      IF platform.payment_checkout_hold_live(a) IS NOT TRUE THEN
        RETURN CASE WHEN h.expires_at<=clock_timestamp() THEN 'HOLD_EXPIRED' ELSE 'AGREEMENT_CHANGED' END;
      END IF;
      RETURN NULL;
    END $$""",
    APPLY: r"""CREATE FUNCTION platform.scheduling_apply_paid_hold(p_job uuid,p_claim uuid)
    RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE j platform.messaging_jobs%ROWTYPE:=platform.messaging_guard(p_job,p_claim);
      a app.payment_checkout_attempts%ROWTYPE; c app.conversations%ROWTYPE;
      o app.payment_obligations%ROWTYPE; h app.reservation_holds%ROWTYPE;
      slot app.availability_options%ROWTYPE; resource uuid; moment timestamptz;
      booking uuid; message uuid; box uuid; problem text; net numeric;
    BEGIN
      IF current_database()<>'asm_test' OR j.kind<>'APPLY_PAID_HOLD'
        THEN RAISE EXCEPTION 'STALE_CLAIM' USING ERRCODE='P2001'; END IF;
      SELECT p.* INTO STRICT a FROM app.payment_movements m
        JOIN app.payment_checkout_attempts p
          ON (p.workspace_id,p.business_id,p.shop_id,p.id)=(m.workspace_id,m.business_id,m.shop_id,m.attempt_id)
        WHERE (m.workspace_id,m.id,m.kind,p.connection_id)=(j.workspace_id,j.id,'PAYMENT',j.connection_id)
          AND m.credited;
      SELECT * INTO STRICT c FROM app.conversations
        WHERE (workspace_id,business_id,id,client_id,connection_id)
          =(a.workspace_id,a.business_id,a.conversation_id,a.client_id,a.connection_id)
        FOR NO KEY UPDATE;
      SELECT id INTO resource FROM app.scheduling_resources
        WHERE (workspace_id,business_id)=(a.workspace_id,a.business_id) FOR UPDATE;
      SELECT * INTO STRICT o FROM app.payment_obligations
        WHERE (workspace_id,business_id,id)=(a.workspace_id,a.business_id,a.obligation_id)
        FOR NO KEY UPDATE;
      PERFORM platform.messaging_guard(p_job,p_claim);

      -- Read the database clock after waiting for both resource and payment locks.
      moment:=clock_timestamp();
      net:=platform.paid_hold_net(a);
      IF net>=o.amount_minor AND NOT EXISTS(
        SELECT 1 FROM platform.paid_hold_results r
        WHERE (r.workspace_id,r.business_id)=(a.workspace_id,a.business_id)
          AND (r.hold_id=a.hold_id OR (r.obligation_id=o.id AND r.appointment_id IS NOT NULL))
      ) THEN
        SELECT * INTO STRICT h FROM app.reservation_holds
          WHERE (workspace_id,business_id,id,session_id,allocation_id)
            =(a.workspace_id,a.business_id,a.hold_id,o.session_id,a.allocation_id);
        SELECT * INTO STRICT slot FROM app.availability_options
          WHERE (workspace_id,business_id,id)=(h.workspace_id,h.business_id,h.option_id);
        problem:=platform.scheduling_paid_hold_problem(a,h,slot,resource,moment);
        IF problem IS NULL THEN
          booking:=(platform.scheduling_convert_hold(h,slot,a.timezone,moment)->>'appointment_id')::uuid;
          message:=uuidv7();
          box:=uuidv7();
        END IF;
        INSERT INTO platform.paid_hold_results(workspace_id,business_id,hold_id,obligation_id,
          attempt_id,appointment_id,message_id,outbox_id,issue,credited_minor)
          VALUES(a.workspace_id,a.business_id,h.id,o.id,a.id,booking,message,box,
            problem,least(net,9007199254740991)::bigint);
        IF booking IS NOT NULL THEN
          INSERT INTO app.messages(workspace_id,id,conversation_id,connection_id,provider_chat_id,
            direction,content_type,text,occurred_at)
            VALUES(a.workspace_id,message,c.id,c.connection_id,c.provider_chat_id,'OUTBOUND','TEXT',
              'Запись подтверждена на '||to_char(slot.visit_start AT TIME ZONE a.timezone,'DD.MM.YYYY HH24:MI')||
              ' ('||a.timezone||').',moment);
          INSERT INTO app.outbox_events(workspace_id,id,connection_id,message_id,kind)
            VALUES(a.workspace_id,box,c.connection_id,message,'SEND_PAID_HOLD_CONFIRMATION');
          INSERT INTO platform.messaging_jobs(workspace_id,connection_id,kind,outbox_id,correlation_id)
            VALUES(a.workspace_id,c.connection_id,'SEND_PAID_HOLD_CONFIRMATION',box,j.correlation_id);
        END IF;
      END IF;
      UPDATE platform.messaging_jobs SET status='SUCCEEDED',claim_token=NULL,lease_until=NULL,worker_id=NULL,
        error_code=NULL,completed_at=clock_timestamp(),version=version+1 WHERE id=j.id;
    END $$""",
    DELIVERY: r"""CREATE FUNCTION platform.paid_hold_delivery_scope(j platform.messaging_jobs)
    RETURNS app.messages LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
    DECLARE r platform.paid_hold_results%ROWTYPE; a app.payment_checkout_attempts%ROWTYPE;
      c app.conversations%ROWTYPE; msg app.messages%ROWTYPE;
    BEGIN
      IF current_database()<>'asm_test' OR j.kind<>'SEND_PAID_HOLD_CONFIRMATION'
        THEN RAISE EXCEPTION 'STALE_CLAIM' USING ERRCODE='P2001'; END IF;
      SELECT result.* INTO STRICT r FROM platform.paid_hold_results result JOIN app.outbox_events box
        ON (box.workspace_id,box.id,box.message_id)=(result.workspace_id,result.outbox_id,result.message_id)
        WHERE (box.workspace_id,box.id,box.connection_id,box.kind,box.status)
          =(j.workspace_id,j.outbox_id,j.connection_id,j.kind,'PENDING');
      SELECT * INTO STRICT a FROM app.payment_checkout_attempts
        WHERE (workspace_id,business_id,id,hold_id,obligation_id,connection_id)
          =(r.workspace_id,r.business_id,r.attempt_id,r.hold_id,r.obligation_id,j.connection_id);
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
        OR platform.human_context_admission(a.workspace_id,c.id,NULL) IS DISTINCT FROM 'CURRENT'
        THEN RETURN NULL; END IF;

      -- Serialize against cancel/reschedule before authorizing an exact time.
      PERFORM 1 FROM app.scheduling_resources
        WHERE (workspace_id,business_id)=(a.workspace_id,a.business_id) FOR UPDATE;
      IF NOT EXISTS(
        SELECT 1 FROM app.appointments p JOIN app.resource_allocations l
          ON (l.workspace_id,l.business_id,l.resource_id,l.id,l.session_id)
            =(p.workspace_id,p.business_id,p.resource_id,p.allocation_id,p.session_id)
        WHERE (p.workspace_id,p.business_id,p.id,p.hold_id,p.allocation_id,p.session_id,p.status)
          =(r.workspace_id,r.business_id,r.appointment_id,a.hold_id,a.allocation_id,a.session_id,'CONFIRMED')
          AND l.kind='APPOINTMENT' AND l.released_at IS NULL AND clock_timestamp()<p.visit_start
      ) THEN RETURN NULL; END IF;
      SELECT * INTO STRICT msg FROM app.messages
        WHERE (workspace_id,id,conversation_id,connection_id,provider_chat_id,direction,content_type)
          =(a.workspace_id,r.message_id,c.id,c.connection_id,c.provider_chat_id,'OUTBOUND','TEXT');
      RETURN msg;
    EXCEPTION WHEN SQLSTATE 'P2301' THEN RETURN NULL;
    END $$""",
    PROBE: r"""CREATE FUNCTION platform.paid_hold_send_probe(p_job uuid,p_claim uuid)
    RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE j platform.messaging_jobs%ROWTYPE:=platform.messaging_guard(p_job,p_claim);
      msg app.messages%ROWTYPE:=platform.paid_hold_delivery_scope(j);
      rights platform.telegram_connection_state%ROWTYPE;
    BEGIN
      IF msg.id IS NULL THEN RETURN NULL; END IF;
      SELECT * INTO rights FROM platform.telegram_connection_state
        WHERE (workspace_id,connection_id)=(j.workspace_id,j.connection_id);
      IF NOT FOUND THEN RETURN NULL; END IF;
      PERFORM platform.messaging_guard(p_job,p_claim);
      UPDATE platform.messaging_jobs SET telegram_probe_claim=p_claim,
        telegram_probe_generation=rights.generation,telegram_probe_version=rights.observation_version WHERE id=j.id;
      RETURN platform.telegram_probe_json(rights);
    END $$""",
    SEND: r"""CREATE FUNCTION platform.paid_hold_send_begin(
      p_job uuid,p_claim uuid,p_generation bigint,p_version bigint,p_observation jsonb
    ) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE j platform.messaging_jobs%ROWTYPE:=platform.messaging_guard(p_job,p_claim);
      msg app.messages%ROWTYPE:=platform.paid_hold_delivery_scope(j);
      conn app.channel_connections%ROWTYPE; observation jsonb; dispatch uuid:=gen_random_uuid();
    BEGIN
      IF msg.id IS NOT NULL THEN
        SELECT * INTO STRICT conn FROM app.channel_connections
          WHERE (workspace_id,id)=(j.workspace_id,j.connection_id);
        IF conn.provider='TELEGRAM' AND p_observation IS NOT NULL THEN
          IF (j.telegram_probe_claim,j.telegram_probe_generation,j.telegram_probe_version)
            IS DISTINCT FROM (p_claim,p_generation,p_version)
            THEN RAISE EXCEPTION 'STALE_CLAIM' USING ERRCODE='P2001'; END IF;
          observation:=platform.telegram_save_observation(j.workspace_id,j.connection_id,p_generation,p_version,p_observation);
          IF observation->>'code'='UNAVAILABLE'
            AND (observation->>'generation')::bigint=p_generation
            AND (observation->>'observation_version')::bigint>p_version THEN
            PERFORM platform.messaging_guard(p_job,p_claim);
            RETURN jsonb_build_object('code','UNAVAILABLE','status',
              platform.messaging_reschedule(j.id,'DEPENDENCY_UNAVAILABLE',true)->>'status');
          END IF;
        END IF;
      END IF;
      PERFORM platform.messaging_guard(p_job,p_claim);
      IF msg.id IS NULL OR (conn.provider='TELEGRAM' AND (
        observation->>'code' IS DISTINCT FROM 'OBSERVED'
        OR platform.telegram_can_send(j.workspace_id,j.connection_id,msg.conversation_id,true) IS NOT TRUE
      )) THEN
        PERFORM platform.messaging_reschedule(j.id,'NOT_ALLOWED',false);
        RETURN jsonb_build_object('code','NOT_ALLOWED','status','FAILED');
      END IF;
      -- Rights checks and apply both commit before the transport can see a permit.
      UPDATE app.outbox_events SET status='DISPATCHING',attempt_id=dispatch,error_code=NULL,version=version+1
        WHERE (workspace_id,id)=(j.workspace_id,j.outbox_id);
      UPDATE platform.messaging_jobs SET last_attempt_id=NULL,last_claim_token=NULL,last_outcome=NULL,
        last_provider_message_id=NULL,last_error_code=NULL WHERE id=j.id;
      RETURN jsonb_build_object('code','PERMITTED','job_id',j.id,'claim_token',p_claim,'attempt_id',dispatch,
        'workspace_id',j.workspace_id,'connection_id',j.connection_id,'provider',conn.provider,
        'bot_identity',conn.bot_identity,'external_connection_id',conn.external_connection_id,
        'chat_id',msg.provider_chat_id,'text',msg.text);
    END $$""",
    REVIEWS: r"""CREATE OR REPLACE FUNCTION platform.payment_reconciliation_reviews_owner(
      p_business uuid,p_before uuid
    ) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE ws uuid:=platform.scheduling_owner_scope(p_business,'schedule');
    BEGIN
      RETURN (
        WITH unbound AS (
          SELECT q.id,jsonb_build_object('id',q.id,'amount_minor',q.observed_amount_minor,
            'currency',q.observed_currency,'reason',q.reason) AS value
          FROM platform.payment_reconciliation_inbox q
          WHERE (q.workspace_id,q.business_id)=(ws,p_business)
            AND q.kind='PAYMENT' AND q.status='REVIEW' AND q.reason='UNBOUND_PAYMENT'
            AND q.attempt_id IS NULL AND q.observed_amount_minor IS NOT NULL AND q.observed_currency IS NOT NULL
            AND (p_before IS NULL OR q.id<p_before)
          ORDER BY q.id DESC LIMIT 51
        ), paid_page AS (
          SELECT r.* FROM platform.paid_hold_results r
          WHERE (r.workspace_id,r.business_id)=(ws,p_business) AND r.issue IS NOT NULL
            AND (p_before IS NULL OR r.id<p_before)
          ORDER BY r.id DESC LIMIT 51
        ), paid AS (
          -- The review keeps the original decision. Its amounts come from the
          -- current verified movements for the original hold and obligation.
          SELECT r.id,jsonb_build_object('id',r.id,'amount_minor',least(totals.received,9007199254740991),
            'overpaid_minor',least(greatest(totals.received-totals.refunded-o.amount_minor,0),9007199254740991),
            'currency',o.currency,
            'reason','PAID_HOLD_NOT_CONFIRMED','booking_issue',r.issue,'hold_id',r.hold_id,
            'visit_start',platform.quote_timestamp(s.visit_start),'timezone',a.timezone) AS value
          FROM paid_page r
          JOIN app.payment_obligations o
            ON (o.workspace_id,o.business_id,o.id)=(r.workspace_id,r.business_id,r.obligation_id)
          JOIN app.payment_checkout_attempts a
            ON (a.workspace_id,a.business_id,a.id,a.hold_id,a.obligation_id)
              =(r.workspace_id,r.business_id,r.attempt_id,r.hold_id,r.obligation_id)
          JOIN app.reservation_holds h ON (h.workspace_id,h.business_id,h.id)=(r.workspace_id,r.business_id,r.hold_id)
          JOIN app.availability_options s ON (s.workspace_id,s.business_id,s.id)=(h.workspace_id,h.business_id,h.option_id)
          CROSS JOIN LATERAL (
            SELECT coalesce(sum(m.amount_minor) FILTER (WHERE m.kind='PAYMENT'),0) AS received,
              coalesce(sum(m.amount_minor) FILTER (WHERE m.kind='REFUND'),0) AS refunded
            FROM app.payment_checkout_attempts p JOIN app.payment_movements m
              ON (m.workspace_id,m.business_id,m.attempt_id,m.shop_id)=(p.workspace_id,p.business_id,p.id,p.shop_id)
            WHERE (p.workspace_id,p.business_id,p.hold_id,p.obligation_id)
              =(r.workspace_id,r.business_id,r.hold_id,r.obligation_id)
              AND m.currency=o.currency
          ) totals
        ), page AS MATERIALIZED (
          SELECT * FROM (SELECT * FROM unbound UNION ALL SELECT * FROM paid) reviews ORDER BY id DESC LIMIT 51
        )
        SELECT jsonb_build_object(
          'items',coalesce((
            SELECT jsonb_agg(value ORDER BY id DESC) FROM (SELECT * FROM page ORDER BY id DESC LIMIT 50) shown
          ),'[]'::jsonb),
          'next_cursor',CASE WHEN count(*)>50 THEN (array_agg(id ORDER BY id DESC))[50] END
        )
        FROM page
      );
    END $$""",
}

RUNTIME = (APPLY, PROBE, SEND, REVIEWS)


def dependencies():
    from pathlib import Path

    from alembic.script import ScriptDirectory

    scripts = op.get_context().script or ScriptDirectory(str(Path(__file__).resolve().parents[1]))
    prior = scripts.get_revision(down_revision).module
    checkout, scoped, profile, callers = prior.prior_sql()
    current, current_callers = prior.schema_sql(
        checkout, profile, callers, prior.scoped_sql(checkout, scoped)
    )
    return (
        prior,
        checkout,
        scripts.get_revision("0029").module,
        scripts.get_revision("0034").module,
        scripts.get_revision("0035").module,
        current,
        current_callers,
    )


def changed_functions(checkout, delivery, appointments, rescheduling):
    _, original = checkout.kernel_changes(delivery)
    complete = appointments.FUNCTIONS[appointments.COMPLETE_CHOICE]
    mutation = complete[
        complete.index("      UPDATE app.resource_allocations") : complete.index("    END $$")
    ]
    changed = {
        signature: sql.replace(f"'{checkout.KIND}'", f"'{checkout.KIND}','{SEND_KIND}'")
        for signature, sql in original.items()
        if signature != "platform.turn_material()"
    }
    preflight = "platform.turn_preflight(platform.messaging_jobs,boolean,boolean)"
    changed[preflight] = checkout.replace(
        changed[preflight],
        "        IF j.kind='PROCESS_INBOX' THEN",
        f"        IF j.kind='{APPLY_KIND}' THEN RETURN;\n        ELSIF j.kind='PROCESS_INBOX' THEN",
    )
    material = "platform.turn_material()"
    changed[material] = checkout.replace(
        original[material],
        "          ) THEN RETURN NEW; END IF;",
        """          ) OR EXISTS(SELECT 1 FROM platform.paid_hold_results r
            WHERE (r.workspace_id,r.message_id)=(NEW.workspace_id,NEW.id)
          ) THEN RETURN NEW; END IF;""",
    ).replace(f"'{checkout.KIND}'", f"'{checkout.KIND}','{SEND_KIND}'")
    changed[appointments.COMPLETE_CHOICE] = checkout.replace(
        complete,
        mutation,
        "      RETURN platform.scheduling_convert_hold(h,slot,offered.timezone,moment);\n",
    ).replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)
    owner_booking = rescheduling.OWNER_BOOKING_SQL
    changed[appointments.OWNER_BOOKING] = checkout.replace(
        checkout.replace(
            owner_booking,
            "      moment timestamptz; snapshot jsonb; history jsonb;",
            "      moment timestamptz; snapshot jsonb; history jsonb; q app.quotes%ROWTYPE;",
        ),
        "      PERFORM platform.scheduling_agreement(ws,p_selection);",
        "      q:=platform.scheduling_agreement(ws,p_selection);",
    ).replace(
        "      RETURN jsonb_build_object('session_id',session,'booking',snapshot,'history',history);",
        """      RETURN jsonb_build_object('session_id',session,'booking',snapshot,'history',history)
        || CASE WHEN q.material->'deposit'->>'mode' IN ('FIXED_DEPOSIT','PERCENT_DEPOSIT','FULL_PREPAYMENT')
          THEN jsonb_build_object('requires_prepayment',true) ELSE '{}'::jsonb END;""",
    )
    convert = r"""CREATE FUNCTION platform.scheduling_convert_hold(
      h app.reservation_holds,slot app.availability_options,zone text,moment timestamptz
    ) RETURNS jsonb LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
    DECLARE booking app.appointments%ROWTYPE;
    BEGIN
"""
    return original | {
        appointments.COMPLETE_CHOICE: complete,
        appointments.OWNER_BOOKING: owner_booking,
    }, changed | {CONVERT: convert + mutation.replace("offered.timezone", "zone") + "    END $$"}


def kernel_constraints(checkout, delivery, forward):
    for (table, constraint), check in delivery.KERNEL_CHECKS_0028.items():
        sending = f"'SEND_AI_PHOTO','SEND_QUOTE_TEXT','{checkout.KIND}'"
        if forward:
            sending += f",'{SEND_KIND}'"
        check = check.replace("'SEND_AI_PHOTO'", sending)
        if forward and constraint == "messaging_jobs_kind_check":
            check = check.replace("'ESCALATION_TIMER'", f"'ESCALATION_TIMER','{APPLY_KIND}'")
        if forward and constraint == "messaging_jobs_check":
            check = check.replace(
                "OR (kind='ESCALATION_TIMER'",
                f"OR (kind='{APPLY_KIND}' AND inbox_id IS NULL AND outbox_id IS NULL AND file_id IS NULL "
                "AND turn_id IS NULL AND escalation_id IS NULL AND id=correlation_id) OR (kind='ESCALATION_TIMER'",
            )
        op.execute(
            f"ALTER TABLE {table} DROP CONSTRAINT {constraint}, ADD CONSTRAINT {constraint} {check}"
        )


def schema_sql(prior, profile, callers, definitions):
    new_callers = {
        name: sql.replace(prior.PROFILE, PROFILE).replace("'0040'", "'0041'")
        for name, sql in callers.items()
    }
    additions = []
    extra = 0
    for signature, sql in (definitions | {prior.PROFILE: profile} | new_callers).items():
        header, body, _ = sql.split("$$")
        old = re.search(r"\('" + re.escape(signature) + r"',[a-f0-9'\w,]+\),", profile)
        execute = signature in RUNTIME or (old is not None and old.group().endswith(",true),"))
        if old:
            profile = profile[: old.start()] + profile[old.end() :]
        else:
            extra += 1
        additions.append(
            f"('{signature}','{hashlib.sha256(body.encode()).hexdigest()}',"
            f"'{('plpgsql' if 'LANGUAGE plpgsql' in header else 'sql')}',"
            f"{str('SECURITY DEFINER' in header).lower()},"
            f"'{('s' if ' STABLE ' in header else 'v')}',{str(execute).lower()})"
        )
    columns = (
        "workspace_id,business_id,id,hold_id,obligation_id,attempt_id,"
        "appointment_id,message_id,outbox_id,issue,credited_minor"
    )
    expected = (
        f"('{RESULTS}',ARRAY[{','.join(repr(column) for column in columns.split(','))}]::text[])"
    )
    profile = (
        profile.replace(prior.PROFILE, PROFILE)
        .replace(" AS (VALUES ", " AS (VALUES " + ",\n".join(additions) + ",\n", 1)
        .replace(
            "columns_expected(table_name,column_names) AS (VALUES ",
            f"columns_expected(table_name,column_names) AS (VALUES {expected},\n",
            1,
        )
        .replace("FROM functions)=478", f"FROM functions)={478 + extra}")
        .replace("FROM expected)=477", f"FROM expected)={477 + extra}")
        .replace("FROM tables)=106", "FROM tables)=107")
        .replace("FROM columns_expected)=106", "FROM columns_expected)=107")
        .replace("FROM tables WHERE name IN (", f"FROM tables WHERE name IN ('{RESULTS}',", 1)
        .replace("'0040'", "'0041'")
        .replace(prior.NONFUNCTION, NONFUNCTION)
    )
    return profile, new_callers


def upgrade():
    prior, checkout, delivery, appointments, rescheduling, profile, callers = dependencies()
    _, changed = changed_functions(checkout, delivery, appointments, rescheduling)
    op.execute(TABLE_SQL)
    op.execute(f"ALTER TABLE {RESULTS} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {RESULTS} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY paid_hold_migrator ON {RESULTS} TO asm_migrator USING(true) WITH CHECK(true)"
    )
    op.execute(f"REVOKE ALL ON {RESULTS} FROM PUBLIC,asm_runtime")
    op.execute(
        f"CREATE INDEX paid_hold_reviews ON {RESULTS}(workspace_id,business_id,id DESC) WHERE issue IS NOT NULL"
    )
    op.execute(
        f"CREATE UNIQUE INDEX paid_hold_confirmed_obligation ON {RESULTS}(workspace_id,business_id,obligation_id) WHERE appointment_id IS NOT NULL"
    )
    kernel_constraints(checkout, delivery, True)
    op.execute(changed[CONVERT])
    op.execute(f"REVOKE ALL ON FUNCTION {CONVERT} FROM PUBLIC,asm_runtime")
    for signature, sql in FUNCTIONS.items():
        op.execute(sql)
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC,asm_runtime")
        if signature in RUNTIME:
            op.execute(f"GRANT EXECUTE ON FUNCTION {signature} TO asm_runtime")
    for signature, sql in changed.items():
        if signature != CONVERT:
            op.execute(sql)
    op.execute("""CREATE TRIGGER paid_hold_movement_recorded AFTER INSERT ON app.payment_movements
      FOR EACH ROW EXECUTE FUNCTION platform.paid_hold_movement_recorded()""")
    # Older verified money follows the same coverage and expiry rules. Queue
    # one representative verified payment per original hold.
    op.execute("""DO $$ DECLARE movement app.payment_movements%ROWTYPE;
      BEGIN
        FOR movement IN
          SELECT DISTINCT ON (m.workspace_id,m.business_id,a.hold_id) m.*
          FROM app.payment_movements m JOIN app.payment_checkout_attempts a
            ON (m.workspace_id,m.business_id,m.attempt_id,m.shop_id)=(a.workspace_id,a.business_id,a.id,a.shop_id)
          WHERE m.kind='PAYMENT' AND m.credited
          ORDER BY m.workspace_id,m.business_id,a.hold_id,m.id DESC
        LOOP
          PERFORM platform.paid_hold_queue(movement);
        END LOOP;
      END $$""")
    new_profile, new_callers = schema_sql(prior, profile, callers, FUNCTIONS | changed)
    for sql in new_callers.values():
        op.execute(sql)
    op.execute(new_profile)
    op.execute(f"REVOKE ALL ON FUNCTION {PROFILE} FROM PUBLIC,asm_runtime")


def downgrade():
    prior, checkout, delivery, appointments, rescheduling, _, callers = dependencies()
    original, _ = changed_functions(checkout, delivery, appointments, rescheduling)
    op.execute(
        f"LOCK TABLE app.payment_movements,platform.messaging_jobs,{RESULTS} IN ACCESS EXCLUSIVE MODE"
    )
    op.execute(f"""DO $$ BEGIN
      IF EXISTS(SELECT 1 FROM {RESULTS})
        OR EXISTS(SELECT 1 FROM platform.messaging_jobs WHERE kind IN ('{APPLY_KIND}','{SEND_KIND}'))
        THEN RAISE EXCEPTION 'PAID_HOLD_DURABLE_DATA' USING ERRCODE='55000';
      END IF;
    END $$""")
    for sql in callers.values():
        op.execute(sql)
    op.execute(f"DROP FUNCTION {PROFILE}")
    op.execute("DROP TRIGGER paid_hold_movement_recorded ON app.payment_movements")
    for sql in (original | {REVIEWS: prior.FUNCTIONS[REVIEWS]}).values():
        op.execute(sql.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1))
    for signature in reversed(FUNCTIONS):
        if signature != REVIEWS:
            op.execute(f"DROP FUNCTION {signature}")
    op.execute(f"DROP FUNCTION {CONVERT}")
    op.execute(f"DROP TABLE {RESULTS}")
    kernel_constraints(checkout, delivery, False)
