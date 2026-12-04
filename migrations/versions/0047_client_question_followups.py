"""One bounded LOCAL/TEST follow-up for a delivered M7 date clarification."""

import hashlib
import re

from alembic import op

revision = "0047"
down_revision = "0046"
branch_labels = None
depends_on = None

KIND = "SEND_CLIENT_QUESTION_FOLLOWUP"
POLICIES = "platform.client_question_followup_policies"
GOALS = "platform.client_question_followups"
APPOINTMENT_GOALS = "platform.appointment_reminders"
ROUTE_COLUMN = """route_detail text CHECK(route_detail IS NULL OR (
      skip_reason IS NOT DISTINCT FROM 'ROUTE_UNAVAILABLE'
      AND route_detail IN ('REPLY_WINDOW_EXPIRED','REPLY_RIGHTS_MISSING')))"""
PROFILE = "platform.client_question_followup_schema_profile()"
NONFUNCTION = "3ffa54461ce3ae68ef4a9ada77dc4090a55973c634e5abe44b7e5505f126a559"
NOW = "platform.client_question_followup_now()"
VERSION = "platform.client_question_version(platform.scheduling_turn_actions)"
CURRENT = "platform.client_question_current(platform.client_question_followups)"
ACTIVITY = "platform.client_question_activity(platform.client_question_followups)"
QUEUE = "platform.client_question_queue()"
INGRESS = "platform.client_question_controlled_ingress()"
BLOCK = "platform.client_question_block(platform.messaging_jobs,platform.client_question_followups)"
REPLY_DETAIL = "platform.reminder_reply_detail(uuid,uuid,uuid)"
REJECT = "platform.client_question_reject(platform.messaging_jobs,platform.client_question_followups,text)"
PROBE = "platform.client_question_probe(uuid,uuid)"
BEGIN = "platform.client_question_begin(uuid,uuid,bigint,bigint,jsonb)"
TASKS = "platform.reminder_tasks(uuid)"
CONTINUATION = "platform.scheduling_pending_clarification(platform.ai_runs,app.messages)"
RUNTIME = (PROBE, BEGIN, TASKS)

TABLES = {
    POLICIES: """CREATE TABLE platform.client_question_followup_policies (
      workspace_id uuid NOT NULL, business_id uuid NOT NULL,
      revision integer NOT NULL CHECK(revision>0), enabled boolean NOT NULL DEFAULT false,
      delay_minutes integer NOT NULL CHECK(delay_minutes BETWEEN 1 AND 1440),
      useful_minutes integer NOT NULL CHECK(useful_minutes BETWEEN 1 AND 1440),
      policy_timezone text NOT NULL CHECK(
        (policy_timezone='UTC' OR policy_timezone ~ '^[A-Za-z_]+(/[A-Za-z0-9_+-]+)+$')
        AND timezone(policy_timezone,make_timestamptz(2000,1,1,0,0,0,'UTC')) IS NOT NULL),
      quiet_start_minute integer NOT NULL CHECK(quiet_start_minute BETWEEN 0 AND 1439),
      quiet_end_minute integer NOT NULL CHECK(quiet_end_minute BETWEEN 0 AND 1439),
      min_interval_minutes integer NOT NULL CHECK(min_interval_minutes BETWEEN 0 AND 10080),
      owner_user_account_id uuid NOT NULL,
      PRIMARY KEY(workspace_id,business_id),
      FOREIGN KEY(workspace_id,business_id) REFERENCES app.businesses(workspace_id,id),
      FOREIGN KEY(workspace_id,owner_user_account_id)
        REFERENCES platform.workspace_memberships(workspace_id,user_account_id)
    )""",
    GOALS: f"""CREATE TABLE platform.client_question_followups (
      workspace_id uuid NOT NULL, business_id uuid NOT NULL, id uuid NOT NULL,
      conversation_id uuid NOT NULL, client_id uuid NOT NULL,
      connection_id uuid NOT NULL, chat_id text NOT NULL,
      run_id uuid NOT NULL, question_outbox_id uuid NOT NULL,
      question_outbox_version bigint NOT NULL CHECK(question_outbox_version>0),
      source_message_id uuid NOT NULL, source_version text NOT NULL,
      question_version bytea NOT NULL CHECK(octet_length(question_version)=32),
      request_id uuid NOT NULL, session_id uuid NOT NULL,
      control_generation bigint NOT NULL CHECK(control_generation>0),
      policy_revision integer NOT NULL CHECK(policy_revision>0), owner_user_account_id uuid NOT NULL,
      sent_at timestamptz NOT NULL, due_at timestamptz NOT NULL, expires_at timestamptz NOT NULL,
      deferred_until timestamptz, dispatch_started_at timestamptz, message_id uuid,
      skip_reason text CHECK(skip_reason IN
        ('STALE_QUESTION','REPLIED','EXPIRED','POLICY_CHANGED','HUMAN','CONTROL_CHANGED',
         'QUIET_HOURS','FREQUENCY_LIMIT','ROUTE_UNAVAILABLE')),
      {ROUTE_COLUMN},
      PRIMARY KEY(workspace_id,id),
      UNIQUE(workspace_id,question_outbox_id),
      UNIQUE(workspace_id,message_id),
      FOREIGN KEY(workspace_id,business_id,conversation_id,client_id,run_id)
        REFERENCES platform.scheduling_turn_actions(workspace_id,business_id,conversation_id,client_id,run_id),
      FOREIGN KEY(workspace_id,question_outbox_id,connection_id)
        REFERENCES app.outbox_events(workspace_id,id,connection_id),
      FOREIGN KEY(workspace_id,conversation_id,client_id,connection_id,chat_id)
        REFERENCES app.conversations(workspace_id,id,client_id,connection_id,provider_chat_id),
      FOREIGN KEY(workspace_id,source_message_id) REFERENCES app.messages(workspace_id,id),
      FOREIGN KEY(workspace_id,request_id) REFERENCES app.service_requests(workspace_id,id),
      FOREIGN KEY(workspace_id,session_id) REFERENCES app.service_sessions(workspace_id,id),
      FOREIGN KEY(workspace_id,owner_user_account_id)
        REFERENCES platform.workspace_memberships(workspace_id,user_account_id),
      FOREIGN KEY(workspace_id,id) REFERENCES platform.messaging_jobs(workspace_id,id) DEFERRABLE INITIALLY DEFERRED,
      FOREIGN KEY(workspace_id,message_id) REFERENCES app.messages(workspace_id,id) DEFERRABLE INITIALLY DEFERRED,
      CHECK(isfinite(sent_at) AND sent_at<due_at AND due_at<expires_at AND isfinite(expires_at)),
      CHECK(due_at<deferred_until AND deferred_until<expires_at),
      CHECK((message_id IS NULL)=(dispatch_started_at IS NULL))
    )""",
}

INDEXES = (
    """CREATE INDEX client_question_recipient_dispatch_idx ON platform.client_question_followups
      (workspace_id,business_id,client_id,dispatch_started_at DESC) WHERE dispatch_started_at IS NOT NULL""",
    """CREATE INDEX client_question_pending_inbox_idx ON platform.inbox_events
      (workspace_id,connection_id,(normalized_event->>'chat_id'),received_at) WHERE status='PENDING'""",
)

FUNCTIONS = {
    NOW: """CREATE FUNCTION platform.client_question_followup_now()
    RETURNS timestamptz LANGUAGE sql VOLATILE SET search_path=pg_catalog,pg_temp AS $$ SELECT clock_timestamp() $$""",
    VERSION: """CREATE FUNCTION platform.client_question_version(a platform.scheduling_turn_actions)
    RETURNS bytea LANGUAGE sql IMMUTABLE SET search_path=pg_catalog,pg_temp AS $$
      SELECT sha256(convert_to(jsonb_build_array(a.result,a.selection,a.prior_sources,a.timezone)::text,'UTF8'))
    $$""",
    CURRENT: """CREATE FUNCTION platform.client_question_current(f platform.client_question_followups)
    RETURNS boolean LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
      SELECT EXISTS(
        SELECT 1 FROM platform.scheduling_turn_actions a
        JOIN platform.ai_runs r ON (r.workspace_id,r.id,r.connection_id,r.control_generation)
          =(f.workspace_id,a.run_id,f.connection_id,f.control_generation)
        JOIN platform.ai_deliveries d ON (d.workspace_id,d.run_id,d.outbox_id)
          =(a.workspace_id,a.run_id,f.question_outbox_id)
        JOIN app.outbox_events b ON (b.workspace_id,b.id,b.connection_id,b.version,b.completed_at)
          =(f.workspace_id,f.question_outbox_id,f.connection_id,f.question_outbox_version,f.sent_at)
        JOIN app.messages m ON (m.workspace_id,m.id,m.conversation_id,m.provider_chat_id)
          =(b.workspace_id,b.message_id,f.conversation_id,f.chat_id)
        JOIN app.conversations c ON (c.workspace_id,c.id,c.business_id,c.client_id,c.connection_id,c.provider_chat_id)
          =(f.workspace_id,f.conversation_id,f.business_id,f.client_id,f.connection_id,f.chat_id)
        JOIN app.service_sessions s ON (s.workspace_id,s.id)=(f.workspace_id,f.session_id)
        JOIN app.service_orders o ON (o.workspace_id,o.id,o.request_id)=(s.workspace_id,s.order_id,f.request_id)
        JOIN app.service_requests q ON (q.workspace_id,q.id,q.business_id,q.conversation_id,q.client_id)
          =(o.workspace_id,o.request_id,f.business_id,f.conversation_id,f.client_id)
        JOIN app.quote_acceptances qa ON (qa.workspace_id,qa.id,qa.request_id)=(o.workspace_id,o.acceptance_id,q.id)
        JOIN platform.quote_delivery_intents qi ON (qi.workspace_id,qi.quote_id)=(qa.workspace_id,qa.quote_id)
        JOIN app.quotes quote ON (quote.workspace_id,quote.id)=(qa.workspace_id,qa.quote_id)
        LEFT JOIN app.approval_requests approval ON (approval.workspace_id,approval.id)
          =(quote.workspace_id,(quote.material->>'approval_id')::uuid)
        WHERE (a.workspace_id,a.business_id,a.conversation_id,a.client_id,a.run_id,a.outbox_id)
            =(f.workspace_id,f.business_id,f.conversation_id,f.client_id,f.run_id,f.question_outbox_id)
          AND (a.source_message_id,a.source_version)=(f.source_message_id,f.source_version)
          AND a.phase='DONE' AND a.result->>'outcome'='CLARIFICATION'
          AND a.result->'preference'->>'question'='DATE'
          AND (a.selection->>'request_id',a.selection->>'session_id',a.selection->>'quote_id')
            =(f.request_id::text,f.session_id::text,qa.quote_id::text)
          AND b.kind='SEND_AI_TEXT' AND b.status='SENT'
          AND s.status='PLANNED' AND s.scheduled_at IS NULL
          AND qi.hold_reason IS DISTINCT FROM 'REVOKED'
          AND approval.retired_reason IS DISTINCT FROM 'REVOKED'
          AND platform.client_question_version(a)=f.question_version
          AND platform.scheduling_chat_sources_current(a)
      )
    $$""",
    ACTIVITY: """CREATE FUNCTION platform.client_question_activity(f platform.client_question_followups)
    RETURNS text LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
      SELECT CASE
        WHEN EXISTS(
          SELECT 1 FROM app.messages m
          LEFT JOIN app.outbox_events b ON (b.workspace_id,b.message_id)=(m.workspace_id,m.id)
          WHERE (m.workspace_id,m.conversation_id,m.connection_id)=(f.workspace_id,f.conversation_id,f.connection_id)
            AND ((m.direction='INBOUND' AND (m.created_at,m.id)>(source.created_at,source.id))
              OR (b.status='SENT' AND b.completed_at>f.sent_at AND b.id<>f.question_outbox_id
                  AND m.id IS DISTINCT FROM f.message_id))
        ) THEN 'REPLIED'
        WHEN EXISTS(
          SELECT 1 FROM platform.inbox_events i
          JOIN app.conversations c ON (c.workspace_id,c.id)=(f.workspace_id,f.conversation_id)
          JOIN app.client_identities x ON (x.workspace_id,x.id,x.client_id)=(c.workspace_id,c.identity_id,c.client_id)
          WHERE (i.workspace_id,i.connection_id,i.normalized_event->>'chat_id')
            =(f.workspace_id,f.connection_id,f.chat_id)
            AND i.status='PENDING' AND i.received_at>source.created_at
            AND (
              (i.normalized_event->>'kind'='CLIENT_MESSAGE'
                AND i.normalized_event->>'sender_id'=x.external_user_id
                AND NOT EXISTS(SELECT 1 FROM app.messages duplicate
                  WHERE (duplicate.workspace_id,duplicate.connection_id,duplicate.provider_chat_id,duplicate.provider_message_id)
                    =(f.workspace_id,f.connection_id,f.chat_id,i.normalized_event->>'message_id')))
              OR (i.normalized_event->>'kind'='MESSAGE_EDITED'
                AND i.normalized_event->>'message_id'=source.provider_message_id)
              OR i.normalized_event->>'kind'='MESSAGE_DELETED'
            )
        ) THEN 'WAITING_INBOX'
      END
      FROM app.messages source WHERE (source.workspace_id,source.id)=(f.workspace_id,f.source_message_id)
    $$""",
    QUEUE: """CREATE FUNCTION platform.client_question_queue()
    RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE a platform.scheduling_turn_actions%ROWTYPE; p platform.client_question_followup_policies%ROWTYPE;
      c app.conversations%ROWTYPE; goal uuid:=uuidv7(); due timestamptz;
    BEGIN
      IF current_database() NOT IN ('asm_test','asm_local') THEN RETURN NEW; END IF;
      SELECT action.* INTO a FROM platform.scheduling_turn_actions action
      JOIN platform.ai_deliveries d ON (d.workspace_id,d.run_id,d.outbox_id)
        =(action.workspace_id,action.run_id,action.outbox_id)
      WHERE (d.workspace_id,d.outbox_id)=(NEW.workspace_id,NEW.id) AND action.phase='DONE'
        AND action.intent='list_availability' AND action.result->>'outcome'='CLARIFICATION'
        AND action.result->'preference'->>'question'='DATE'
        AND action.selection->>'request_id'=action.result->'preference'->>'request_id'
        AND action.selection->>'session_id' IS NOT NULL;
      IF NOT FOUND THEN RETURN NEW; END IF;
      SELECT * INTO p FROM platform.client_question_followup_policies
        WHERE (workspace_id,business_id)=(a.workspace_id,a.business_id) AND enabled;
      IF NOT FOUND THEN RETURN NEW; END IF;
      SELECT conv.* INTO c FROM app.conversations conv
      JOIN app.messages m ON (m.workspace_id,m.conversation_id,m.connection_id,m.provider_chat_id)
        =(conv.workspace_id,conv.id,conv.connection_id,conv.provider_chat_id)
      JOIN platform.ai_runs r ON (r.workspace_id,r.id,r.connection_id,r.control_generation)
        =(conv.workspace_id,a.run_id,conv.connection_id,conv.control_generation)
      WHERE (conv.workspace_id,conv.business_id,conv.client_id,conv.id,conv.connection_id,m.id)
        =(a.workspace_id,a.business_id,a.client_id,a.conversation_id,NEW.connection_id,NEW.message_id)
        AND conv.control_mode='AI';
      IF NOT FOUND THEN RETURN NEW; END IF;
      due:=NEW.completed_at+make_interval(mins=>p.delay_minutes);
      INSERT INTO platform.client_question_followups(
        workspace_id,business_id,id,conversation_id,client_id,connection_id,chat_id,run_id,
        question_outbox_id,question_outbox_version,source_message_id,source_version,question_version,
        request_id,session_id,control_generation,policy_revision,owner_user_account_id,sent_at,due_at,expires_at)
      VALUES(a.workspace_id,a.business_id,goal,c.id,c.client_id,c.connection_id,c.provider_chat_id,a.run_id,
        NEW.id,NEW.version,a.source_message_id,a.source_version,platform.client_question_version(a),
        (a.selection->>'request_id')::uuid,(a.selection->>'session_id')::uuid,c.control_generation,p.revision,
        p.owner_user_account_id,NEW.completed_at,due,due+make_interval(mins=>p.useful_minutes))
      ON CONFLICT (workspace_id,question_outbox_id) DO NOTHING;
      IF FOUND THEN
        INSERT INTO platform.messaging_jobs(workspace_id,id,connection_id,kind,available_at,correlation_id)
          VALUES(a.workspace_id,goal,c.connection_id,'SEND_CLIENT_QUESTION_FOLLOWUP',due,goal);
      END IF;
      RETURN NEW;
    END $$""",
    INGRESS: """CREATE FUNCTION platform.client_question_controlled_ingress()
    RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
    BEGIN
      -- Telegram ingress already takes this lock before recording its Inbox.
      PERFORM 1 FROM app.conversations WHERE (workspace_id,connection_id,provider_chat_id)
        =(NEW.workspace_id,NEW.connection_id,NEW.normalized_event->>'chat_id') FOR NO KEY UPDATE;
      RETURN NEW;
    END $$""",
    BLOCK: """CREATE FUNCTION platform.client_question_block(
      j platform.messaging_jobs,f platform.client_question_followups
    ) RETURNS text LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
    DECLARE c app.conversations%ROWTYPE; p platform.client_question_followup_policies%ROWTYPE;
      cc app.channel_connections%ROWTYPE; activity text; moment timestamptz; reply_route boolean;
    BEGIN
      IF current_database() NOT IN ('asm_test','asm_local') OR j.kind<>'SEND_CLIENT_QUESTION_FOLLOWUP'
        OR (j.workspace_id,j.id,j.connection_id) IS DISTINCT FROM (f.workspace_id,f.id,f.connection_id)
        THEN RETURN 'STALE_QUESTION'; END IF;
      PERFORM 1 FROM app.businesses WHERE (workspace_id,id,status)=(f.workspace_id,f.business_id,'ACTIVE') FOR SHARE;
      IF NOT FOUND THEN RETURN 'POLICY_CHANGED'; END IF;
      SELECT * INTO cc FROM app.channel_connections
        WHERE (workspace_id,business_id,id)=(f.workspace_id,f.business_id,f.connection_id) FOR SHARE;
      PERFORM platform.messaging_lock_billing_workspace(f.workspace_id);
      PERFORM 1 FROM platform.telegram_connection_state
        WHERE (workspace_id,connection_id)=(f.workspace_id,f.connection_id) FOR NO KEY UPDATE;
      reply_route:=FOUND;
      SELECT * INTO c FROM app.conversations
        WHERE (workspace_id,business_id,id,client_id,connection_id,provider_chat_id)
          =(f.workspace_id,f.business_id,f.conversation_id,f.client_id,f.connection_id,f.chat_id) FOR NO KEY UPDATE;
      IF NOT FOUND THEN RETURN 'STALE_QUESTION'; END IF;
      IF c.control_mode='HUMAN' THEN RETURN 'HUMAN'; END IF;
      IF c.control_generation<>f.control_generation THEN RETURN 'CONTROL_CHANGED'; END IF;
      -- Calendar writers lock the session before allocating time.
      PERFORM 1 FROM app.service_sessions WHERE (workspace_id,id)=(f.workspace_id,f.session_id) FOR SHARE;
      IF platform.client_question_current(f) IS NOT TRUE OR
        platform.scheduling_session_commitment(f.workspace_id,f.business_id,f.session_id) IS NOT NULL
        THEN RETURN 'STALE_QUESTION'; END IF;
      SELECT * INTO p FROM platform.client_question_followup_policies
        WHERE (workspace_id,business_id,revision,owner_user_account_id)
          =(f.workspace_id,f.business_id,f.policy_revision,f.owner_user_account_id) AND enabled FOR UPDATE;
      IF NOT FOUND THEN RETURN 'POLICY_CHANGED'; END IF;
      moment:=platform.client_question_followup_now();
      IF moment>=f.expires_at THEN RETURN 'EXPIRED'; END IF;
      IF moment<greatest(f.due_at,f.deferred_until) THEN RETURN 'NOT_DUE'; END IF;
      activity:=platform.client_question_activity(f);
      IF activity IS NOT NULL THEN RETURN activity; END IF;
      IF platform.appointment_reminder_quiet(
        p.policy_timezone,p.quiet_start_minute,p.quiet_end_minute,moment)
        THEN RETURN 'QUIET_HOURS'; END IF;
      IF EXISTS(SELECT 1 FROM platform.client_question_followups other
        WHERE (other.workspace_id,other.business_id,other.client_id)=(f.workspace_id,f.business_id,f.client_id)
          AND other.id<>f.id AND other.dispatch_started_at>moment-make_interval(mins=>p.min_interval_minutes))
        THEN RETURN 'FREQUENCY_LIMIT'; END IF;
      IF cc.status IS DISTINCT FROM 'ACTIVE' OR platform.messaging_manual_send_allowed(f.workspace_id) IS NOT TRUE
        OR (cc.provider='TELEGRAM' AND (
          NOT reply_route OR platform.human_context_admission(f.workspace_id,c.id,NULL) IS DISTINCT FROM 'CURRENT'
          OR NOT EXISTS(SELECT 1 FROM platform.channel_routes q JOIN app.client_identities i
            ON (i.workspace_id,i.id,i.client_id,i.provider,i.external_user_id)
              =(c.workspace_id,c.identity_id,c.client_id,'TELEGRAM',c.provider_chat_id)
            WHERE (q.workspace_id,q.connection_id,q.provider,q.bot_identity,q.route_key)
              =(cc.workspace_id,cc.id,cc.provider,cc.bot_identity,cc.external_connection_id))))
        OR cc.provider NOT IN ('TELEGRAM','CONTROLLED') OR (cc.provider='CONTROLLED' AND current_database()<>'asm_test')
        THEN RETURN 'ROUTE_UNAVAILABLE'; END IF;
      RETURN NULL;
    EXCEPTION WHEN SQLSTATE 'P2301' THEN RETURN 'ROUTE_UNAVAILABLE';
    END $$""",
    REPLY_DETAIL: """CREATE FUNCTION platform.reminder_reply_detail(p_workspace uuid,p_connection uuid,p_conversation uuid)
    RETURNS text LANGUAGE sql VOLATILE SET search_path=pg_catalog,pg_temp AS $$
      SELECT CASE
        WHEN s.can_reply IS FALSE THEN 'REPLY_RIGHTS_MISSING'
        WHEN s.is_enabled IS TRUE AND s.can_reply IS TRUE
          AND clock_at.moment>=c.last_client_inbound_at+interval '24 hours' THEN 'REPLY_WINDOW_EXPIRED'
      END
      FROM platform.telegram_connection_state s JOIN app.conversations c
        ON (c.workspace_id,c.connection_id)=(s.workspace_id,s.connection_id)
      CROSS JOIN (SELECT clock_timestamp() AS moment) clock_at
      WHERE (s.workspace_id,s.connection_id,c.id)=(p_workspace,p_connection,p_conversation)
        AND s.observed_generation=s.generation AND s.error_code IS NULL
        AND s.observation_xid=pg_current_xact_id_if_assigned()
        AND s.observed_at>clock_at.moment-interval '30 seconds'
    $$""",
    REJECT: """CREATE FUNCTION platform.client_question_reject(
      j platform.messaging_jobs,f platform.client_question_followups,p_reason text
    ) RETURNS jsonb LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
    DECLARE next_allowed timestamptz; moment timestamptz:=platform.client_question_followup_now();
    BEGIN
      IF p_reason='NOT_DUE' THEN
        next_allowed:=greatest(f.due_at,f.deferred_until);
      ELSIF p_reason='WAITING_INBOX' THEN
        next_allowed:=least(f.expires_at,clock_timestamp()+interval '1 second');
      ELSIF p_reason='QUIET_HOURS' AND f.deferred_until IS NULL THEN
        SELECT greatest(candidate,moment) INTO next_allowed
        FROM platform.client_question_followup_policies p
        CROSS JOIN LATERAL generate_series(date_trunc('minute',moment),
          f.expires_at,interval '1 minute') AS minutes(candidate)
        WHERE (p.workspace_id,p.business_id)=(f.workspace_id,f.business_id)
          AND candidate<f.expires_at AND NOT platform.appointment_reminder_quiet(
            p.policy_timezone,p.quiet_start_minute,p.quiet_end_minute,greatest(candidate,moment))
        ORDER BY candidate LIMIT 1;
        IF next_allowed IS NOT NULL THEN
          UPDATE platform.client_question_followups SET deferred_until=next_allowed
            WHERE (workspace_id,id)=(f.workspace_id,f.id);
        END IF;
      END IF;
      IF next_allowed IS NOT NULL THEN
        PERFORM platform.appointment_reminder_release(j,next_allowed);
        RETURN jsonb_build_object('code','UNAVAILABLE','status','PENDING');
      END IF;
      UPDATE platform.client_question_followups SET skip_reason=p_reason,
        route_detail=CASE WHEN p_reason='ROUTE_UNAVAILABLE' THEN coalesce(f.route_detail,
          platform.reminder_reply_detail(f.workspace_id,f.connection_id,f.conversation_id)) END
        WHERE (workspace_id,id)=(f.workspace_id,f.id);
      PERFORM platform.messaging_reschedule(j.id,'NOT_ALLOWED',false);
      RETURN jsonb_build_object('code','NOT_ALLOWED','status','FAILED');
    END $$""",
    PROBE: """CREATE FUNCTION platform.client_question_probe(p_job uuid,p_claim uuid)
    RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE j platform.messaging_jobs%ROWTYPE:=platform.messaging_guard(p_job,p_claim);
      f platform.client_question_followups%ROWTYPE; s platform.telegram_connection_state%ROWTYPE;
      blocked text;
    BEGIN
      IF j.kind<>'SEND_CLIENT_QUESTION_FOLLOWUP' OR j.outbox_id IS NOT NULL
        THEN RAISE EXCEPTION 'STALE_CLAIM' USING ERRCODE='P2001'; END IF;
      SELECT * INTO STRICT f FROM platform.client_question_followups WHERE (workspace_id,id)=(j.workspace_id,j.id);
      blocked:=coalesce(f.skip_reason,platform.client_question_block(j,f));
      PERFORM platform.messaging_guard(p_job,p_claim);
      IF blocked IS NOT NULL THEN
        PERFORM platform.client_question_reject(j,f,blocked);
        RETURN NULL;
      END IF;
      SELECT * INTO s FROM platform.telegram_connection_state
        WHERE (workspace_id,connection_id)=(f.workspace_id,f.connection_id);
      IF NOT FOUND THEN RETURN jsonb_build_object('provider','CONTROLLED','probe',NULL); END IF;
      UPDATE platform.messaging_jobs SET telegram_probe_claim=p_claim,
        telegram_probe_generation=s.generation,telegram_probe_version=s.observation_version WHERE id=j.id;
      RETURN jsonb_build_object('provider','TELEGRAM','probe',platform.telegram_probe_json(s));
    END $$""",
    BEGIN: """CREATE FUNCTION platform.client_question_begin(
      p_job uuid,p_claim uuid,p_generation bigint,p_version bigint,p_observation jsonb
    ) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE j platform.messaging_jobs%ROWTYPE:=platform.messaging_guard(p_job,p_claim);
      f platform.client_question_followups%ROWTYPE; s platform.telegram_connection_state%ROWTYPE;
      cc app.channel_connections%ROWTYPE; blocked text; moment timestamptz;
      box uuid:=uuidv7(); message uuid:=uuidv7(); dispatch uuid:=gen_random_uuid();
      body constant text:='Подскажите, на какую дату посмотреть варианты?';
    BEGIN
      IF j.kind<>'SEND_CLIENT_QUESTION_FOLLOWUP' OR j.outbox_id IS NOT NULL
        THEN RAISE EXCEPTION 'STALE_CLAIM' USING ERRCODE='P2001'; END IF;
      SELECT * INTO STRICT f FROM platform.client_question_followups WHERE (workspace_id,id)=(j.workspace_id,j.id);
      blocked:=coalesce(f.skip_reason,platform.client_question_block(j,f));
      PERFORM platform.messaging_guard(p_job,p_claim);
      IF blocked IS NOT NULL THEN RETURN platform.client_question_reject(j,f,blocked); END IF;
      SELECT * INTO STRICT cc FROM app.channel_connections
        WHERE (workspace_id,business_id,id)=(f.workspace_id,f.business_id,f.connection_id);
      IF cc.provider='TELEGRAM' THEN
        IF p_observation IS NULL THEN
          RETURN platform.client_question_reject(j,f,'ROUTE_UNAVAILABLE');
        END IF;
        IF (j.telegram_probe_claim,j.telegram_probe_generation,j.telegram_probe_version)
          IS DISTINCT FROM (p_claim,p_generation,p_version)
          THEN RAISE EXCEPTION 'STALE_CLAIM' USING ERRCODE='P2001'; END IF;
        SELECT * INTO STRICT s FROM platform.telegram_connection_state
          WHERE (workspace_id,connection_id)=(f.workspace_id,f.connection_id);
        IF (s.generation,s.observation_version) IS DISTINCT FROM (p_generation,p_version) THEN
          PERFORM platform.appointment_reminder_release(j,least(f.expires_at,clock_timestamp()+interval '1 second'));
          RETURN jsonb_build_object('code','UNAVAILABLE','status','PENDING');
        END IF;
        IF platform.telegram_save_observation(f.workspace_id,f.connection_id,p_generation,p_version,p_observation)->>'code'
            IS DISTINCT FROM 'OBSERVED'
          OR platform.telegram_can_send(f.workspace_id,f.connection_id,f.conversation_id,true) IS NOT TRUE
          THEN blocked:='ROUTE_UNAVAILABLE'; END IF;
      END IF;
      -- A boundary crossed during admission wins even after a successful rights read.
      moment:=platform.client_question_followup_now();
      blocked:=coalesce(platform.client_question_block(j,f),blocked);
      IF blocked IS NOT NULL THEN RETURN platform.client_question_reject(j,f,blocked); END IF;
      PERFORM platform.messaging_guard(p_job,p_claim);
      UPDATE platform.client_question_followups SET message_id=message,dispatch_started_at=moment
        WHERE (workspace_id,id)=(f.workspace_id,f.id);
      INSERT INTO app.messages(workspace_id,id,conversation_id,connection_id,provider_chat_id,
        direction,content_type,text,occurred_at)
        VALUES(f.workspace_id,message,f.conversation_id,f.connection_id,f.chat_id,'OUTBOUND','TEXT',body,clock_timestamp());
      INSERT INTO app.outbox_events(workspace_id,id,connection_id,message_id,kind,status,attempt_id)
        VALUES(f.workspace_id,box,f.connection_id,message,j.kind,'DISPATCHING',dispatch);
      UPDATE platform.messaging_jobs SET outbox_id=box WHERE id=j.id;
      RETURN jsonb_build_object('code','PERMITTED','job_id',j.id,'claim_token',p_claim,'attempt_id',dispatch,
        'workspace_id',f.workspace_id,'connection_id',f.connection_id,'provider',cc.provider,
        'bot_identity',cc.bot_identity,'external_connection_id',cc.external_connection_id,'chat_id',f.chat_id,'text',body);
    END $$""",
    TASKS: """CREATE FUNCTION platform.reminder_tasks(p_business uuid)
    RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE ws uuid:=app.current_workspace_id();
      actor uuid:=nullif(current_setting('asm.actor_id',true),'')::uuid;
    BEGIN
      PERFORM platform.turn_require_isolation();
      IF ws IS NULL OR platform.messaging_lock_owner(ws,actor) IS NOT TRUE
        THEN RAISE EXCEPTION 'ACCESS_DENIED' USING ERRCODE='P2001'; END IF;
      PERFORM 1 FROM app.businesses WHERE (workspace_id,id,status)=(ws,p_business,'ACTIVE') FOR SHARE;
      IF NOT FOUND THEN RAISE EXCEPTION 'NOT_FOUND' USING ERRCODE='P2001'; END IF;
      RETURN coalesce((
        WITH candidates AS (
          SELECT f.id,f.due_at,'DATE_QUESTION' AS kind,f.conversation_id,f.client_id,f.connection_id,
            f.question_outbox_id,NULL::uuid AS appointment_id,f.route_detail,
            f.skip_reason='ROUTE_UNAVAILABLE' AS already_visible
          FROM platform.client_question_followups f
          JOIN app.conversations c ON (c.workspace_id,c.id,c.control_generation)
            =(f.workspace_id,f.conversation_id,f.control_generation)
          WHERE (f.workspace_id,f.business_id,f.owner_user_account_id)=(ws,p_business,actor)
            AND (f.skip_reason='ROUTE_UNAVAILABLE' OR (f.skip_reason IS NULL AND f.message_id IS NOT NULL))
            AND c.control_mode='AI' AND f.expires_at>platform.client_question_followup_now()
            AND platform.client_question_current(f) AND platform.client_question_activity(f) IS NULL
          UNION ALL
          SELECT r.id,r.due_at,'APPOINTMENT',r.conversation_id,r.client_id,r.connection_id,
            NULL,r.appointment_id,r.route_detail,true
          FROM platform.appointment_reminders r
          WHERE (r.workspace_id,r.business_id,r.owner_user_account_id)=(ws,p_business,actor)
            AND platform.appointment_reminder_review(p_business,r.appointment_id)->>'reason'='ROUTE_UNAVAILABLE'
        ), outcomes AS (
          SELECT t.*, b.status='FAILED' AND b.error_code='NOT_ALLOWED'
            AND j.last_outcome='NOT_SENT_PERMANENT' AND j.last_error_code='NOT_ALLOWED' AS refused
          FROM candidates t
          JOIN app.channel_connections route ON (route.workspace_id,route.business_id,route.id,route.provider)
            =(ws,p_business,t.connection_id,'TELEGRAM')
          JOIN platform.messaging_jobs j ON (j.workspace_id,j.id,j.connection_id)=(ws,t.id,t.connection_id)
          LEFT JOIN app.outbox_events b ON (b.workspace_id,b.id,b.connection_id,b.kind,b.attempt_id)
            =(j.workspace_id,j.outbox_id,j.connection_id,j.kind,j.last_attempt_id)
        )
        SELECT jsonb_agg(jsonb_build_object('id',id,'kind',kind,'reason','ROUTE_UNAVAILABLE',
          'route_detail',coalesce(route_detail,CASE WHEN refused THEN 'SEND_REFUSED' ELSE 'UNAVAILABLE' END),
          'conversation_id',conversation_id,'client_id',client_id,'question_outbox_id',question_outbox_id,
          'appointment_id',appointment_id,'assignee_user_account_id',actor) ORDER BY due_at,id)
        FROM outcomes WHERE already_visible OR refused
      ),'[]'::jsonb);
    END $$""",
}

TRIGGERS = {
    "client_question_queue": """CREATE TRIGGER client_question_queue AFTER UPDATE OF status ON app.outbox_events
      FOR EACH ROW WHEN (OLD.status='DISPATCHING' AND NEW.status='SENT' AND NEW.kind='SEND_AI_TEXT')
      EXECUTE FUNCTION platform.client_question_queue()""",
    "client_question_controlled_ingress": """CREATE TRIGGER client_question_controlled_ingress
      BEFORE INSERT ON platform.inbox_events FOR EACH ROW WHEN (NEW.provider='CONTROLLED')
      EXECUTE FUNCTION platform.client_question_controlled_ingress()""",
}


def dependencies():
    from pathlib import Path

    from alembic.script import ScriptDirectory

    scripts = op.get_context().script or ScriptDirectory(str(Path(__file__).resolve().parents[1]))
    policy = scripts.get_revision(down_revision).module
    reminder, profile, callers, replace, recovery = policy.dependencies()
    changed = policy.changed_functions(reminder, replace, recovery)
    profile, callers = policy.schema_sql(reminder, profile, callers, changed)
    _, _, _, checkout, delivery, paid, kernel = reminder.dependencies()
    _, prior_kernel = reminder.kernel_sql(checkout, delivery, paid, kernel)
    prior = prior_kernel | {
        policy.RECOVER: changed[policy.RECOVER],
        reminder.LINK: reminder.FUNCTIONS[reminder.LINK],
        policy.RELEASE: policy.HELPERS[policy.RELEASE],
        policy.REJECT: policy.HELPERS[policy.REJECT],
        CONTINUATION: scripts.get_revision("0037").module.FUNCTIONS[CONTINUATION],
    }
    return policy, reminder, profile, callers, prior, replace, checkout, delivery, paid


def changed_functions(policy, reminder, prior, replace):
    changed = {}
    for signature, sql in prior.items():
        updated = sql.replace(f"'{reminder.KIND}'", f"'{reminder.KIND}','{KIND}'")
        if signature == reminder.LINK:
            updated = replace(
                sql,
                "IF OLD.kind='SEND_APPOINTMENT_REMINDER'",
                "IF OLD.kind IN ('SEND_APPOINTMENT_REMINDER','SEND_CLIENT_QUESTION_FOLLOWUP')",
            )
            updated = replace(
                updated,
                """        AND EXISTS(SELECT 1 FROM platform.appointment_reminders r JOIN app.outbox_events b""",
                """        AND (EXISTS(SELECT 1 FROM platform.appointment_reminders r JOIN app.outbox_events b""",
            )
            updated = replace(
                updated,
                """            AND b.kind=OLD.kind AND r.skip_reason IS NULL)""",
                """            AND b.kind=OLD.kind AND r.skip_reason IS NULL)
        OR EXISTS(SELECT 1 FROM platform.client_question_followups f JOIN app.outbox_events b
          ON (b.workspace_id,b.message_id,b.connection_id,b.id)=(f.workspace_id,f.message_id,f.connection_id,NEW.outbox_id)
          WHERE (f.workspace_id,f.id,f.connection_id)=(OLD.workspace_id,OLD.id,OLD.connection_id)
            AND b.kind=OLD.kind AND f.skip_reason IS NULL))""",
            )
        elif signature == policy.RECOVER:
            updated = replace(
                sql,
                f"j.kind='{reminder.KIND}'",
                f"j.kind IN ('{reminder.KIND}','{KIND}')",
            )
        elif signature == policy.RELEASE:
            updated = replace(
                sql,
                """WHERE (id,workspace_id,kind,status,claim_token)
        =(j.id,j.workspace_id,'SEND_APPOINTMENT_REMINDER','RUNNING',j.claim_token)""",
                """WHERE (id,workspace_id,status,claim_token)=(j.id,j.workspace_id,'RUNNING',j.claim_token)
        AND kind=j.kind AND kind IN ('SEND_APPOINTMENT_REMINDER','SEND_CLIENT_QUESTION_FOLLOWUP')""",
            )
        elif signature == policy.REJECT:
            updated = replace(
                sql,
                "UPDATE platform.appointment_reminders SET skip_reason=p_reason",
                """UPDATE platform.appointment_reminders SET skip_reason=p_reason,
        route_detail=CASE WHEN p_reason='ROUTE_UNAVAILABLE' THEN coalesce(r.route_detail,
          platform.reminder_reply_detail(r.workspace_id,r.connection_id,r.conversation_id)) END""",
            )
        elif signature == "platform.turn_preflight(platform.messaging_jobs,boolean,boolean)":
            updated = replace(
                updated,
                f"j.kind='{reminder.KIND}','{KIND}'",
                f"j.kind IN ('{reminder.KIND}','{KIND}')",
            )
        elif signature == "platform.messaging_finish_send(uuid,uuid,uuid,text,text,text,integer)":
            updated = replace(
                updated,
                "        SELECT * INTO STRICT box FROM app.outbox_events",
                """        IF j.kind='SEND_CLIENT_QUESTION_FOLLOWUP' AND p_outcome='NOT_SENT_RETRYABLE' THEN
          p_outcome:='NOT_SENT_PERMANENT';
          p_retry_after_seconds:=NULL;
        END IF;
        SELECT * INTO STRICT box FROM app.outbox_events""",
            )
        elif signature == "platform.turn_material()":
            updated = replace(
                updated,
                """            WHERE (r.workspace_id,r.message_id,r.connection_id)=(NEW.workspace_id,NEW.id,NEW.connection_id)
          ) THEN RETURN NEW; END IF;""",
                """            WHERE (r.workspace_id,r.message_id,r.connection_id)=(NEW.workspace_id,NEW.id,NEW.connection_id)
          ) OR EXISTS(SELECT 1 FROM platform.client_question_followups f
            WHERE (f.workspace_id,f.message_id,f.connection_id)=(NEW.workspace_id,NEW.id,NEW.connection_id)
          ) THEN RETURN NEW; END IF;""",
            )
        elif signature == CONTINUATION:
            updated = replace(
                sql,
                "SELECT box.id AS outbox_id",
                "SELECT box.id AS outbox_id,msg.id AS message_id",
            )
            updated = replace(
                updated,
                """      JOIN platform.ai_deliveries d ON (d.workspace_id,d.outbox_id)=(m.workspace_id,previous.outbox_id)""",
                """      LEFT JOIN platform.client_question_followups f ON (f.workspace_id,f.message_id,f.conversation_id,
        f.client_id,f.connection_id,f.control_generation)
        =(r.workspace_id,previous.message_id,r.conversation_id,r.client_id,r.connection_id,r.control_generation)
        AND EXISTS(SELECT 1 FROM platform.messaging_jobs j
          WHERE (j.workspace_id,j.id,j.outbox_id,j.kind)
            =(f.workspace_id,f.id,previous.outbox_id,'SEND_CLIENT_QUESTION_FOLLOWUP'))
      JOIN platform.ai_deliveries d ON (d.workspace_id,d.outbox_id)
        =(m.workspace_id,coalesce(f.question_outbox_id,previous.outbox_id))""",
            )
            updated = replace(
                updated,
                "        AND m.occurred_at>=origin.occurred_at",
                """        AND (f.id IS NULL OR platform.client_question_current(f))
        AND m.occurred_at>=origin.occurred_at""",
            )
        # Replace lists, never change the comparison of a single kind.
        if updated != sql:
            changed[signature] = updated.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)
    return changed


def constraints(reminder, checkout, delivery, paid, forward):
    for (table, name), constraint in delivery.KERNEL_CHECKS_0028.items():
        constraint = constraint.replace(
            "'SEND_AI_PHOTO'",
            f"'SEND_AI_PHOTO','SEND_QUOTE_TEXT','{checkout.KIND}','{paid.SEND_KIND}'",
        )
        if name == "messaging_jobs_kind_check":
            constraint = constraint.replace(
                "'ESCALATION_TIMER'", f"'ESCALATION_TIMER','{paid.APPLY_KIND}'"
            )
        if name == "messaging_jobs_check":
            constraint = constraint.replace(
                "OR (kind='ESCALATION_TIMER'",
                f"OR (kind='{paid.APPLY_KIND}' AND inbox_id IS NULL AND outbox_id IS NULL AND file_id IS NULL "
                "AND turn_id IS NULL AND escalation_id IS NULL AND id=correlation_id) OR (kind='ESCALATION_TIMER'",
            )
            kinds = f"'{reminder.KIND}','{KIND}'" if forward else f"'{reminder.KIND}'"
            constraint = checkout.replace(
                constraint,
                "(kind='FETCH_IMAGE'",
                f"(kind IN ({kinds}) AND inbox_id IS NULL AND file_id IS NULL AND turn_id IS NULL "
                "AND id=correlation_id) OR (kind='FETCH_IMAGE'",
            )
            if not forward:
                constraint = constraint.replace(f"kind IN ({kinds})", f"kind={kinds}")
        else:
            kinds = f"'{reminder.KIND}','{KIND}'" if forward else f"'{reminder.KIND}'"
            constraint = constraint.replace(f"'{paid.SEND_KIND}'", f"'{paid.SEND_KIND}',{kinds}")
        op.execute(
            f"ALTER TABLE {table} DROP CONSTRAINT {name}, ADD CONSTRAINT {name} {constraint}"
        )


def schema_sql(policy, profile, callers, changed):
    new_callers = {
        name: sql.replace(policy.PROFILE, PROFILE).replace("'0046'", "'0047'")
        for name, sql in callers.items()
    }
    additions = []
    for signature, sql in (FUNCTIONS | changed | {policy.PROFILE: profile} | new_callers).items():
        header, body, _ = sql.split("$$")
        old = re.search(r"\('" + re.escape(signature) + r"',[a-f0-9'\w,]+\),", profile)
        execute = signature in RUNTIME or (old is not None and old.group().endswith(",true),"))
        if old is not None:
            profile = profile[: old.start()] + profile[old.end() :]
        volatility = "i" if " IMMUTABLE " in header else "s" if " STABLE " in header else "v"
        additions.append(
            f"('{signature}','{hashlib.sha256(body.encode()).hexdigest()}',"
            f"'{('plpgsql' if 'LANGUAGE plpgsql' in header else 'sql')}',"
            f"{str('SECURITY DEFINER' in header).lower()},'{volatility}',{str(execute).lower()})"
        )
    appointment_row = re.search(
        r"\('" + re.escape(APPOINTMENT_GOALS) + r"',ARRAY\[[^\]]+\]::text\[\]\),", profile
    )
    assert appointment_row is not None
    profile = (
        profile[: appointment_row.start()]
        + appointment_row.group().replace("]::text[]", ",'route_detail']::text[]")
        + profile[appointment_row.end() :]
    )
    columns = {
        POLICIES: "workspace_id,business_id,revision,enabled,delay_minutes,useful_minutes,policy_timezone,"
        "quiet_start_minute,quiet_end_minute,min_interval_minutes,owner_user_account_id",
        GOALS: "workspace_id,business_id,id,conversation_id,client_id,connection_id,chat_id,run_id,"
        "question_outbox_id,question_outbox_version,source_message_id,source_version,question_version,"
        "request_id,session_id,control_generation,policy_revision,owner_user_account_id,sent_at,due_at,"
        "expires_at,deferred_until,dispatch_started_at,message_id,skip_reason,route_detail",
    }
    table_rows = "".join(
        f"('{name}',ARRAY[{','.join(map(repr, names.split(',')))}]::text[]),\n"
        for name, names in columns.items()
    )
    count = len(FUNCTIONS) + 1
    return (
        profile.replace(policy.PROFILE, PROFILE, 1)
        .replace(" AS (VALUES ", " AS (VALUES " + ",\n".join(additions) + ",\n", 1)
        .replace(
            "columns_expected(table_name,column_names) AS (VALUES ",
            "columns_expected(table_name,column_names) AS (VALUES " + table_rows,
            1,
        )
        .replace("FROM functions)=522", f"FROM functions)={522 + count}")
        .replace("FROM expected)=521", f"FROM expected)={521 + count}")
        .replace("FROM tables)=116", "FROM tables)=118")
        .replace("FROM columns_expected)=116", "FROM columns_expected)=118")
        .replace(
            "FROM tables WHERE name IN (", f"FROM tables WHERE name IN ('{POLICIES}','{GOALS}',", 1
        )
        .replace("'0046'", "'0047'")
        .replace(policy.NONFUNCTION, NONFUNCTION),
        new_callers,
    )


def upgrade():
    policy, reminder, profile, callers, prior, replace, checkout, delivery, paid = dependencies()
    changed = changed_functions(policy, reminder, prior, replace)
    op.execute(f"ALTER TABLE {APPOINTMENT_GOALS} ADD COLUMN {ROUTE_COLUMN}")
    for name, ddl in TABLES.items():
        op.execute(ddl)
        op.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {name} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY client_question_migrator ON {name} TO asm_migrator USING(true) WITH CHECK(true)"
        )
        op.execute(f"REVOKE ALL ON {name} FROM PUBLIC,asm_runtime")
    for ddl in INDEXES:
        op.execute(ddl)
    for signature, sql in FUNCTIONS.items():
        op.execute(sql)
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC,asm_runtime")
        if signature in RUNTIME:
            op.execute(f"GRANT EXECUTE ON FUNCTION {signature} TO asm_runtime")
    for sql in changed.values():
        op.execute(sql)
    constraints(reminder, checkout, delivery, paid, True)
    for sql in TRIGGERS.values():
        op.execute(sql)
    new_profile, new_callers = schema_sql(policy, profile, callers, changed)
    for sql in new_callers.values():
        op.execute(sql)
    op.execute(new_profile)
    op.execute(f"REVOKE ALL ON FUNCTION {PROFILE} FROM PUBLIC,asm_runtime")


def downgrade():
    policy, reminder, _, callers, prior, replace, checkout, delivery, paid = dependencies()
    op.execute(
        f"LOCK TABLE platform.inbox_events,app.outbox_events,platform.messaging_jobs,{GOALS},{POLICIES},{APPOINTMENT_GOALS} IN ACCESS EXCLUSIVE MODE"
    )
    op.execute(f"""DO $$ BEGIN
      IF EXISTS(SELECT 1 FROM {GOALS}) OR EXISTS(SELECT 1 FROM {POLICIES})
        OR EXISTS(SELECT 1 FROM platform.messaging_jobs WHERE kind='{KIND}')
        OR EXISTS(SELECT 1 FROM {APPOINTMENT_GOALS} WHERE route_detail IS NOT NULL)
        THEN RAISE EXCEPTION 'CLIENT_QUESTION_DURABLE_DATA' USING ERRCODE='55000';
      END IF;
    END $$""")
    for sql in callers.values():
        op.execute(sql)
    op.execute(f"DROP FUNCTION {PROFILE}")
    op.execute("DROP TRIGGER client_question_controlled_ingress ON platform.inbox_events")
    op.execute("DROP TRIGGER client_question_queue ON app.outbox_events")
    op.execute("DROP INDEX platform.client_question_pending_inbox_idx")
    constraints(reminder, checkout, delivery, paid, False)
    for signature in changed_functions(policy, reminder, prior, replace):
        op.execute(prior[signature].replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1))
    for signature in reversed(FUNCTIONS):
        op.execute(f"DROP FUNCTION {signature}")
    for name in reversed(TABLES):
        op.execute(f"DROP TABLE {name}")
    op.execute(f"ALTER TABLE {APPOINTMENT_GOALS} DROP COLUMN route_detail")
