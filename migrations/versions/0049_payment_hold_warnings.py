"""One TEST payment warning for the original hold, through the durable Outbox."""

import re

from alembic import op

revision = "0049"
down_revision = "0048"
branch_labels = None
depends_on = None

KIND = "SEND_PAYMENT_HOLD_WARNING"
POLICIES = "platform.payment_hold_warning_policies"
GOALS = "platform.payment_hold_warnings"
PROFILE = "platform.payment_hold_warning_schema_profile()"
NONFUNCTION = "18790fe9d6a425be6ca8fdcc3a3c42ecdbd7040e730e14c9e2480685bf759110"

NOW = "platform.payment_hold_warning_now()"
SOURCE = "platform.payment_hold_warning_source(platform.payment_hold_warnings)"
PLAN = "platform.payment_hold_warning_plan()"
BLOCK = (
    "platform.payment_hold_warning_block(platform.messaging_jobs,platform.payment_hold_warnings)"
)
REJECT = "platform.payment_hold_warning_reject(platform.messaging_jobs,platform.payment_hold_warnings,text)"
PROBE = "platform.payment_hold_warning_probe(uuid,uuid)"
BEGIN = "platform.payment_hold_warning_begin(uuid,uuid,bigint,bigint,jsonb)"
TASKS = "platform.payment_hold_warning_tasks(uuid,uuid,uuid)"
CLAIM = "platform.messaging_claim(text,timestamptz,timestamptz,uuid)"
FINISH = "platform.messaging_finish_send(uuid,uuid,uuid,text,text,text,integer)"
RECOVER = "platform.messaging_recover_expired(timestamptz,timestamptz,uuid)"
MATERIAL = "platform.turn_material()"
RUNTIME = (PROBE, BEGIN)

TABLES = {
    POLICIES: """CREATE TABLE platform.payment_hold_warning_policies (
      workspace_id uuid NOT NULL, business_id uuid NOT NULL, revision integer NOT NULL CHECK(revision>0),
      enabled boolean NOT NULL DEFAULT false, lead_minutes integer NOT NULL CHECK(lead_minutes BETWEEN 1 AND 1440),
      policy_timezone text NOT NULL CHECK(length(policy_timezone) BETWEEN 1 AND 80),
      quiet_start_minute integer NOT NULL CHECK(quiet_start_minute BETWEEN 0 AND 1439),
      quiet_end_minute integer NOT NULL CHECK(quiet_end_minute BETWEEN 0 AND 1439),
      min_interval_minutes integer NOT NULL CHECK(min_interval_minutes BETWEEN 0 AND 10080),
      owner_user_account_id uuid NOT NULL,
      PRIMARY KEY(workspace_id,business_id),
      FOREIGN KEY(workspace_id,business_id) REFERENCES app.businesses(workspace_id,id),
      FOREIGN KEY(workspace_id,owner_user_account_id)
        REFERENCES platform.workspace_memberships(workspace_id,user_account_id)
    )""",
    GOALS: """CREATE TABLE platform.payment_hold_warnings (
      workspace_id uuid NOT NULL, business_id uuid NOT NULL, id uuid NOT NULL,
      obligation_id uuid NOT NULL, hold_id uuid NOT NULL,
      source_attempt_id uuid NOT NULL, source_outbox_id uuid NOT NULL,
      client_id uuid NOT NULL, conversation_id uuid NOT NULL, connection_id uuid NOT NULL, chat_id text NOT NULL,
      control_generation bigint NOT NULL, policy_revision integer NOT NULL,
      owner_user_account_id uuid NOT NULL,
      due_at timestamptz NOT NULL CHECK(isfinite(due_at)), expires_at timestamptz NOT NULL CHECK(isfinite(expires_at)),
      message_id uuid, dispatch_started_at timestamptz,
      skip_reason text CHECK(skip_reason IN ('INACTIVE','POLICY_CHANGED','HUMAN_REVIEW','CONTROL_CHANGED',
        'EXPIRED','QUIET_HOURS','FREQUENCY_LIMIT','ROUTE_UNAVAILABLE')),
      route_detail text CHECK(route_detail IN ('REPLY_WINDOW_EXPIRED','REPLY_RIGHTS_MISSING')),
      PRIMARY KEY(workspace_id,id), UNIQUE(workspace_id,business_id,obligation_id,hold_id),
      UNIQUE(workspace_id,message_id),
      FOREIGN KEY(workspace_id,id) REFERENCES platform.messaging_jobs(workspace_id,id) DEFERRABLE INITIALLY DEFERRED,
      FOREIGN KEY(workspace_id,business_id,obligation_id) REFERENCES app.payment_obligations(workspace_id,business_id,id),
      FOREIGN KEY(workspace_id,business_id,hold_id) REFERENCES app.reservation_holds(workspace_id,business_id,id),
      FOREIGN KEY(workspace_id,business_id,source_attempt_id)
        REFERENCES app.payment_checkout_attempts(workspace_id,business_id,id),
      FOREIGN KEY(workspace_id,source_outbox_id) REFERENCES app.outbox_events(workspace_id,id),
      FOREIGN KEY(workspace_id,conversation_id,client_id) REFERENCES app.conversations(workspace_id,id,client_id),
      FOREIGN KEY(workspace_id,connection_id) REFERENCES app.channel_connections(workspace_id,id),
      FOREIGN KEY(workspace_id,owner_user_account_id)
        REFERENCES platform.workspace_memberships(workspace_id,user_account_id),
      FOREIGN KEY(workspace_id,message_id) REFERENCES app.messages(workspace_id,id) DEFERRABLE INITIALLY DEFERRED,
      CHECK(due_at<expires_at),
      CHECK((dispatch_started_at IS NULL)=(message_id IS NULL)),
      CHECK(dispatch_started_at IS NULL OR (isfinite(dispatch_started_at) AND dispatch_started_at>=due_at
        AND dispatch_started_at<expires_at AND skip_reason IS NULL)),
      CHECK(route_detail IS NULL OR skip_reason='ROUTE_UNAVAILABLE')
    )""",
}

INDEX = """CREATE INDEX payment_hold_warning_client_dispatch ON platform.payment_hold_warnings
  (workspace_id,business_id,client_id,dispatch_started_at) WHERE dispatch_started_at IS NOT NULL"""

FUNCTIONS = {
    NOW: """CREATE FUNCTION platform.payment_hold_warning_now()
    RETURNS timestamptz LANGUAGE sql VOLATILE SET search_path=pg_catalog,pg_temp AS $$ SELECT clock_timestamp() $$""",
    SOURCE: """CREATE FUNCTION platform.payment_hold_warning_source(w platform.payment_hold_warnings)
    RETURNS app.payment_checkout_attempts LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
      SELECT a.* FROM app.payment_checkout_attempts a
      JOIN app.payment_obligations o ON (o.workspace_id,o.business_id,o.id)=(a.workspace_id,a.business_id,a.obligation_id)
      JOIN app.reservation_holds h ON (h.workspace_id,h.business_id,h.id,h.allocation_id,h.session_id,h.expires_at)
        =(a.workspace_id,a.business_id,a.hold_id,a.allocation_id,a.session_id,w.expires_at)
      JOIN app.resource_allocations l ON (l.workspace_id,l.business_id,l.id,l.session_id,l.resource_id)
        =(h.workspace_id,h.business_id,h.allocation_id,h.session_id,h.resource_id)
      JOIN app.service_sessions s ON (s.workspace_id,s.order_id,s.id)=(o.workspace_id,o.order_id,h.session_id)
      JOIN app.outbox_events b ON (b.workspace_id,b.id,b.connection_id,b.message_id,b.kind)
        =(a.workspace_id,a.outbox_id,a.connection_id,a.message_id,'SEND_PAYMENT_LINK')
      JOIN app.messages m ON (m.workspace_id,m.id,m.conversation_id,m.connection_id,m.provider_chat_id,m.direction,m.content_type)
        =(a.workspace_id,b.message_id,a.conversation_id,a.connection_id,w.chat_id,'OUTBOUND','TEXT')
      JOIN app.conversations c ON (c.workspace_id,c.id,c.business_id,c.client_id,c.connection_id,c.provider_chat_id)
        =(a.workspace_id,a.conversation_id,a.business_id,a.client_id,a.connection_id,w.chat_id)
      WHERE (a.workspace_id,a.business_id,a.obligation_id,a.hold_id,a.expires_at,a.client_id,a.conversation_id,
          a.connection_id,a.control_generation)
        =(w.workspace_id,w.business_id,w.obligation_id,w.hold_id,w.expires_at,w.client_id,w.conversation_id,
          w.connection_id,w.control_generation)
        AND l.kind='HOLD' AND l.released_at IS NULL AND s.status='PLANNED' AND s.scheduled_at IS NULL
        AND NOT EXISTS(SELECT 1 FROM platform.manual_payment_movements m
          WHERE (m.workspace_id,m.business_id,m.obligation_id)=(a.workspace_id,a.business_id,a.obligation_id))
        AND NOT EXISTS(SELECT 1 FROM app.payment_checkout_attempts other
          WHERE (other.workspace_id,other.business_id,other.obligation_id)=(a.workspace_id,a.business_id,a.obligation_id)
            AND ((other.created_at,other.id)>(a.created_at,a.id)
              OR other.provider_status IN ('waiting_for_capture','succeeded')
              OR EXISTS(SELECT 1 FROM app.payment_movements m
                WHERE (m.workspace_id,m.business_id,m.shop_id,m.attempt_id)
                  =(other.workspace_id,other.business_id,other.shop_id,other.id))))
        AND (
          (b.status='SENT' AND a.status='READY' AND a.provider_status='pending'
            AND EXISTS(SELECT 1 FROM platform.payment_reconciliation_inbox q
              WHERE (q.workspace_id,q.business_id,q.shop_id,q.kind,q.object_id)
                =(a.workspace_id,a.business_id,a.shop_id,'PAYMENT',a.provider_id)
                AND q.status<>'IGNORED')
            AND platform.payment_reconciliation_view(o)->>'status'='UNPAID')
          -- Pending replacements retain the goal, but cannot supply a send permit.
          OR (a.id<>w.source_attempt_id AND a.status IN ('QUEUED','UNKNOWN','WAITING','READY')
            AND b.status IN ('PENDING','DISPATCHING'))
        )
    $$""",
    PLAN: f"""CREATE FUNCTION platform.payment_hold_warning_plan()
    RETURNS void LANGUAGE sql VOLATILE SET search_path=pg_catalog,pg_temp AS $$
      WITH candidates AS (
        SELECT p.workspace_id,p.business_id,a.obligation_id,a.hold_id,a.id AS source_attempt_id,
          a.outbox_id,a.client_id,a.conversation_id,a.connection_id,c.provider_chat_id,
          a.control_generation,p.revision,p.owner_user_account_id,
          a.expires_at-make_interval(mins=>p.lead_minutes) AS due_at,a.expires_at
        FROM platform.payment_hold_warning_policies p
        JOIN app.payment_checkout_attempts a ON (a.workspace_id,a.business_id)=(p.workspace_id,p.business_id)
        JOIN app.outbox_events b ON (b.workspace_id,b.id,b.connection_id,b.message_id,b.kind,b.status)
          =(a.workspace_id,a.outbox_id,a.connection_id,a.message_id,'SEND_PAYMENT_LINK','SENT')
        JOIN app.conversations c ON (c.workspace_id,c.business_id,c.id,c.client_id,c.connection_id)
          =(a.workspace_id,a.business_id,a.conversation_id,a.client_id,a.connection_id)
        JOIN app.messages m ON (m.workspace_id,m.id,m.conversation_id,m.connection_id,m.provider_chat_id)
          =(a.workspace_id,a.message_id,c.id,c.connection_id,c.provider_chat_id)
        WHERE current_database() IN ('asm_test','asm_local') AND p.enabled AND a.status='READY'
          AND a.expires_at>platform.payment_hold_warning_now()
          AND NOT EXISTS(SELECT 1 FROM app.payment_checkout_attempts other
            WHERE (other.workspace_id,other.business_id,other.obligation_id)=(a.workspace_id,a.business_id,a.obligation_id)
              AND (other.created_at,other.id)>(a.created_at,a.id))
          AND NOT EXISTS(SELECT 1 FROM platform.payment_hold_warnings w
            WHERE (w.workspace_id,w.business_id,w.obligation_id,w.hold_id)
              =(a.workspace_id,a.business_id,a.obligation_id,a.hold_id))
        ORDER BY a.expires_at,a.workspace_id,a.business_id,a.obligation_id,a.hold_id LIMIT 32
      ), planned AS (
        INSERT INTO platform.payment_hold_warnings(workspace_id,business_id,id,obligation_id,hold_id,
          source_attempt_id,source_outbox_id,client_id,conversation_id,connection_id,chat_id,control_generation,
          policy_revision,owner_user_account_id,due_at,expires_at)
        SELECT workspace_id,business_id,uuidv7(),obligation_id,hold_id,source_attempt_id,outbox_id,
          client_id,conversation_id,connection_id,provider_chat_id,control_generation,revision,owner_user_account_id,
          due_at,expires_at FROM candidates
        ON CONFLICT(workspace_id,business_id,obligation_id,hold_id) DO NOTHING
        RETURNING workspace_id,id,connection_id,due_at
      )
      INSERT INTO platform.messaging_jobs(workspace_id,id,connection_id,kind,available_at,correlation_id)
        SELECT workspace_id,id,connection_id,'{KIND}',due_at,id FROM planned
    $$""",
    BLOCK: f"""CREATE FUNCTION platform.payment_hold_warning_block(
      j platform.messaging_jobs,w platform.payment_hold_warnings
    ) RETURNS text LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
    DECLARE cc app.channel_connections%ROWTYPE; c app.conversations%ROWTYPE;
      p platform.payment_hold_warning_policies%ROWTYPE; a app.payment_checkout_attempts%ROWTYPE;
      state_exists boolean; moment timestamptz;
    BEGIN
      IF current_database() NOT IN ('asm_test','asm_local') OR j.kind<>'{KIND}'
        OR (j.workspace_id,j.id,j.connection_id) IS DISTINCT FROM (w.workspace_id,w.id,w.connection_id)
        THEN RETURN 'INACTIVE'; END IF;
      IF platform.messaging_lock_owner(w.workspace_id,w.owner_user_account_id) IS NOT TRUE
        THEN RETURN 'POLICY_CHANGED'; END IF;
      PERFORM 1 FROM app.businesses WHERE (workspace_id,id,status)=(w.workspace_id,w.business_id,'ACTIVE') FOR SHARE;
      IF NOT FOUND THEN RETURN 'POLICY_CHANGED'; END IF;
      SELECT * INTO cc FROM app.channel_connections
        WHERE (workspace_id,business_id,id)=(w.workspace_id,w.business_id,w.connection_id) FOR SHARE;
      PERFORM platform.messaging_lock_billing_workspace(w.workspace_id);
      PERFORM 1 FROM platform.telegram_connection_state
        WHERE (workspace_id,connection_id)=(w.workspace_id,w.connection_id) FOR NO KEY UPDATE;
      state_exists:=FOUND;
      SELECT * INTO c FROM app.conversations
        WHERE (workspace_id,business_id,id,client_id,connection_id,provider_chat_id)
          =(w.workspace_id,w.business_id,w.conversation_id,w.client_id,w.connection_id,w.chat_id) FOR NO KEY UPDATE;
      IF NOT FOUND THEN RETURN 'INACTIVE'; END IF;
      a:=platform.payment_hold_warning_source(w);
      IF a.id IS NULL OR platform.payment_checkout_hold_live(a) IS NOT TRUE THEN RETURN 'INACTIVE'; END IF;
      -- Reconciliation writes the known provider Inbox row before the obligation.
      -- Use the same order, after the conversation/resource fence used by M7/M8.
      PERFORM 1 FROM platform.payment_reconciliation_inbox q JOIN app.payment_checkout_attempts attempt
        ON (q.workspace_id,q.business_id,q.shop_id)=(attempt.workspace_id,attempt.business_id,attempt.shop_id)
        AND (q.attempt_id=attempt.id OR (q.kind='PAYMENT' AND q.object_id=attempt.provider_id))
        WHERE (attempt.workspace_id,attempt.business_id,attempt.obligation_id)=(w.workspace_id,w.business_id,w.obligation_id)
        ORDER BY q.id FOR UPDATE OF q;
      PERFORM 1 FROM app.payment_obligations
        WHERE (workspace_id,business_id,id)=(w.workspace_id,w.business_id,w.obligation_id) FOR NO KEY UPDATE;
      a:=platform.payment_hold_warning_source(w);
      IF a.id IS NULL THEN RETURN 'INACTIVE'; END IF;
      SELECT * INTO p FROM platform.payment_hold_warning_policies
        WHERE (workspace_id,business_id,revision,owner_user_account_id)
          =(w.workspace_id,w.business_id,w.policy_revision,w.owner_user_account_id) AND enabled FOR UPDATE;
      IF NOT FOUND OR NOT EXISTS(SELECT 1 FROM pg_timezone_names WHERE name=p.policy_timezone)
        THEN RETURN 'POLICY_CHANGED'; END IF;
      moment:=platform.payment_hold_warning_now();
      IF moment>=w.expires_at THEN RETURN 'EXPIRED'; END IF;
      IF moment<w.due_at THEN RETURN 'NOT_DUE'; END IF;
      IF c.control_mode='HUMAN' THEN RETURN 'HUMAN_REVIEW'; END IF;
      IF c.control_generation<>w.control_generation THEN RETURN 'CONTROL_CHANGED'; END IF;
      IF NOT EXISTS(SELECT 1 FROM app.outbox_events b
        WHERE (b.workspace_id,b.id,b.status)=(a.workspace_id,a.outbox_id,'SENT'))
        THEN RETURN 'LINK_PENDING'; END IF;
      IF platform.appointment_reminder_quiet(
        p.policy_timezone,p.quiet_start_minute,p.quiet_end_minute,moment)
        THEN RETURN 'QUIET_HOURS'; END IF;
      IF EXISTS(SELECT 1 FROM platform.payment_hold_warnings other
        WHERE (other.workspace_id,other.business_id,other.client_id)=(w.workspace_id,w.business_id,w.client_id)
          AND other.id<>w.id AND other.dispatch_started_at>moment-make_interval(mins=>p.min_interval_minutes))
        THEN RETURN 'FREQUENCY_LIMIT'; END IF;
      IF cc.status IS DISTINCT FROM 'ACTIVE' OR platform.messaging_manual_send_allowed(w.workspace_id) IS NOT TRUE
        OR (cc.provider='TELEGRAM' AND (
          NOT state_exists OR platform.human_context_admission(w.workspace_id,c.id,NULL) IS DISTINCT FROM 'CURRENT'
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
    REJECT: """CREATE FUNCTION platform.payment_hold_warning_reject(
      j platform.messaging_jobs,w platform.payment_hold_warnings,p_reason text
    ) RETURNS jsonb LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
    DECLARE next_allowed timestamptz; moment timestamptz:=platform.payment_hold_warning_now();
    BEGIN
      IF p_reason='NOT_DUE' THEN
        next_allowed:=w.due_at;
      ELSIF p_reason='LINK_PENDING' THEN
        next_allowed:=least(w.expires_at,clock_timestamp()+interval '5 seconds');
      ELSIF p_reason='QUIET_HOURS' THEN
        SELECT candidate INTO next_allowed
        FROM platform.payment_hold_warning_policies p
        CROSS JOIN LATERAL generate_series(date_trunc('minute',moment)+interval '1 minute',
          w.expires_at,interval '1 minute') AS minutes(candidate)
        WHERE (p.workspace_id,p.business_id)=(w.workspace_id,w.business_id)
          AND candidate<w.expires_at AND NOT platform.appointment_reminder_quiet(
            p.policy_timezone,p.quiet_start_minute,p.quiet_end_minute,candidate)
        ORDER BY candidate LIMIT 1;
      END IF;
      IF next_allowed IS NOT NULL THEN
        PERFORM platform.appointment_reminder_release(j,next_allowed);
        RETURN jsonb_build_object('code','UNAVAILABLE','status','PENDING');
      END IF;
      UPDATE platform.payment_hold_warnings SET skip_reason=p_reason,
        route_detail=CASE WHEN p_reason='ROUTE_UNAVAILABLE' THEN
          platform.reminder_reply_detail(w.workspace_id,w.connection_id,w.conversation_id) END
        WHERE (workspace_id,id)=(w.workspace_id,w.id);
      PERFORM platform.messaging_reschedule(j.id,'NOT_ALLOWED',false);
      RETURN jsonb_build_object('code','NOT_ALLOWED','status','FAILED');
    END $$""",
    PROBE: f"""CREATE FUNCTION platform.payment_hold_warning_probe(p_job uuid,p_claim uuid)
    RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE j platform.messaging_jobs%ROWTYPE:=platform.messaging_guard(p_job,p_claim);
      w platform.payment_hold_warnings%ROWTYPE; s platform.telegram_connection_state%ROWTYPE;
      blocked text;
    BEGIN
      IF j.kind<>'{KIND}' OR j.outbox_id IS NOT NULL
        THEN RAISE EXCEPTION 'STALE_CLAIM' USING ERRCODE='P2001'; END IF;
      SELECT * INTO STRICT w FROM platform.payment_hold_warnings WHERE (workspace_id,id)=(j.workspace_id,j.id);
      blocked:=coalesce(w.skip_reason,platform.payment_hold_warning_block(j,w));
      PERFORM platform.messaging_guard(p_job,p_claim);
      IF blocked IS NOT NULL THEN
        PERFORM platform.payment_hold_warning_reject(j,w,blocked);
        RETURN NULL;
      END IF;
      SELECT * INTO s FROM platform.telegram_connection_state
        WHERE (workspace_id,connection_id)=(w.workspace_id,w.connection_id);
      IF NOT FOUND THEN RETURN jsonb_build_object('provider','CONTROLLED','probe',NULL); END IF;
      UPDATE platform.messaging_jobs SET telegram_probe_claim=p_claim,
        telegram_probe_generation=s.generation,telegram_probe_version=s.observation_version WHERE id=j.id;
      RETURN jsonb_build_object('provider','TELEGRAM','probe',platform.telegram_probe_json(s));
    END $$""",
    BEGIN: f"""CREATE FUNCTION platform.payment_hold_warning_begin(
      p_job uuid,p_claim uuid,p_generation bigint,p_version bigint,p_observation jsonb
    ) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE j platform.messaging_jobs%ROWTYPE:=platform.messaging_guard(p_job,p_claim);
      w platform.payment_hold_warnings%ROWTYPE; s platform.telegram_connection_state%ROWTYPE;
      cc app.channel_connections%ROWTYPE; a app.payment_checkout_attempts%ROWTYPE; blocked text; moment timestamptz;
      box uuid:=uuidv7(); message uuid:=uuidv7(); dispatch uuid:=gen_random_uuid(); body text;
      visit_start timestamptz; reply_message_id text;
    BEGIN
      IF j.kind<>'{KIND}' OR j.outbox_id IS NOT NULL
        THEN RAISE EXCEPTION 'STALE_CLAIM' USING ERRCODE='P2001'; END IF;
      SELECT * INTO STRICT w FROM platform.payment_hold_warnings WHERE (workspace_id,id)=(j.workspace_id,j.id);
      blocked:=coalesce(w.skip_reason,platform.payment_hold_warning_block(j,w));
      PERFORM platform.messaging_guard(p_job,p_claim);
      IF blocked IS NOT NULL THEN RETURN platform.payment_hold_warning_reject(j,w,blocked); END IF;
      SELECT * INTO STRICT cc FROM app.channel_connections
        WHERE (workspace_id,business_id,id)=(w.workspace_id,w.business_id,w.connection_id);
      IF cc.provider='TELEGRAM' THEN
        IF p_observation IS NULL THEN RETURN platform.payment_hold_warning_reject(j,w,'ROUTE_UNAVAILABLE'); END IF;
        IF (j.telegram_probe_claim,j.telegram_probe_generation,j.telegram_probe_version)
          IS DISTINCT FROM (p_claim,p_generation,p_version)
          THEN RAISE EXCEPTION 'STALE_CLAIM' USING ERRCODE='P2001'; END IF;
        SELECT * INTO STRICT s FROM platform.telegram_connection_state
          WHERE (workspace_id,connection_id)=(w.workspace_id,w.connection_id);
        IF (s.generation,s.observation_version) IS DISTINCT FROM (p_generation,p_version) THEN
          PERFORM platform.appointment_reminder_release(j,least(w.expires_at,clock_timestamp()+interval '1 second'));
          RETURN jsonb_build_object('code','UNAVAILABLE','status','PENDING');
        END IF;
        IF platform.telegram_save_observation(w.workspace_id,w.connection_id,p_generation,p_version,p_observation)->>'code'
            IS DISTINCT FROM 'OBSERVED'
          OR platform.telegram_can_send(w.workspace_id,w.connection_id,w.conversation_id,true) IS NOT TRUE
          THEN blocked:='ROUTE_UNAVAILABLE'; END IF;
      END IF;
      blocked:=coalesce(platform.payment_hold_warning_block(j,w),blocked);
      PERFORM platform.messaging_guard(p_job,p_claim);
      moment:=platform.payment_hold_warning_now();
      IF moment>=w.expires_at THEN blocked:='EXPIRED'; END IF;
      IF blocked IS NOT NULL THEN RETURN platform.payment_hold_warning_reject(j,w,blocked); END IF;
      a:=platform.payment_hold_warning_source(w);
      IF a.id IS NULL THEN RETURN platform.payment_hold_warning_reject(j,w,'INACTIVE'); END IF;
      SELECT opt.visit_start,b.provider_message_id INTO visit_start,reply_message_id
      FROM app.reservation_holds h
      JOIN app.availability_options opt ON (opt.workspace_id,opt.business_id,opt.id)=(h.workspace_id,h.business_id,h.option_id)
      JOIN app.outbox_events b ON (b.workspace_id,b.id,b.connection_id,b.message_id,b.kind,b.status)
        =(a.workspace_id,a.outbox_id,a.connection_id,a.message_id,'SEND_PAYMENT_LINK','SENT')
      WHERE (h.workspace_id,h.business_id,h.id,h.allocation_id,h.session_id,h.expires_at)
        =(a.workspace_id,a.business_id,a.hold_id,a.allocation_id,a.session_id,w.expires_at);
      IF NOT FOUND OR (cc.provider='TELEGRAM' AND NOT platform.telegram_numeric_id(reply_message_id))
        THEN RETURN platform.payment_hold_warning_reject(j,w,'INACTIVE'); END IF;
      body:='Сеанс удержан на '||to_char(visit_start AT TIME ZONE a.timezone,'DD.MM.YYYY "в" HH24:MI')
        ||' ('||a.timezone||'). Если ещё не внесли предоплату '
        ||(a.amount_minor/100)::text||CASE WHEN a.amount_minor%100<>0 THEN ','||lpad((a.amount_minor%100)::text,2,'0') ELSE '' END
        ||' ₽, внесите её до '||to_char(w.expires_at AT TIME ZONE a.timezone,'DD.MM.YYYY HH24:MI:SS')
        ||' ('||a.timezone||') по ссылке для этого сеанса. Если ссылка недоступна, уточните её у мастера.';
      UPDATE platform.payment_hold_warnings SET message_id=message,dispatch_started_at=moment,
        source_attempt_id=a.id,source_outbox_id=a.outbox_id WHERE (workspace_id,id)=(w.workspace_id,w.id);
      INSERT INTO app.messages(workspace_id,id,conversation_id,connection_id,provider_chat_id,
        direction,content_type,text,occurred_at)
        VALUES(w.workspace_id,message,w.conversation_id,w.connection_id,w.chat_id,'OUTBOUND','TEXT',body,clock_timestamp());
      INSERT INTO app.outbox_events(workspace_id,id,connection_id,message_id,kind,status,attempt_id)
        VALUES(w.workspace_id,box,w.connection_id,message,j.kind,'DISPATCHING',dispatch);
      UPDATE platform.messaging_jobs SET outbox_id=box WHERE id=j.id;
      RETURN jsonb_build_object('code','PERMITTED','job_id',j.id,'claim_token',p_claim,'attempt_id',dispatch,
        'workspace_id',w.workspace_id,'connection_id',w.connection_id,'provider',cc.provider,
        'bot_identity',cc.bot_identity,'external_connection_id',cc.external_connection_id,'chat_id',w.chat_id,'text',body,
        'reply_to_message_id',CASE WHEN cc.provider='TELEGRAM' THEN reply_message_id::bigint END);
    END $$""",
    TASKS: f"""CREATE FUNCTION platform.payment_hold_warning_tasks(ws uuid,business uuid,actor uuid)
    RETURNS jsonb LANGUAGE sql VOLATILE SET search_path=pg_catalog,pg_temp AS $$
      WITH visible AS (
        SELECT w.*,a.outbox_id AS link_outbox_id,CASE
          WHEN b.status='UNKNOWN' THEN 'DELIVERY_UNKNOWN'
          WHEN c.control_mode='HUMAN' AND w.dispatch_started_at IS NULL THEN 'HUMAN_REVIEW'
          WHEN c.control_mode='AI' AND c.control_generation=w.control_generation AND (
            w.skip_reason='ROUTE_UNAVAILABLE' OR (b.status='FAILED' AND b.error_code='NOT_ALLOWED'
              AND b.attempt_id=j.last_attempt_id AND j.last_outcome='NOT_SENT_PERMANENT'
              AND j.last_error_code='NOT_ALLOWED'))
            THEN 'ROUTE_UNAVAILABLE' END AS reason,
          CASE WHEN b.status='FAILED' AND b.error_code='NOT_ALLOWED' THEN 'SEND_REFUSED' END AS refused
        FROM platform.payment_hold_warnings w
        JOIN platform.payment_hold_warning_policies p
          ON (p.workspace_id,p.business_id,p.revision,p.owner_user_account_id,p.enabled)
            =(w.workspace_id,w.business_id,w.policy_revision,w.owner_user_account_id,true)
        JOIN app.conversations c ON (c.workspace_id,c.business_id,c.id,c.client_id,c.connection_id,c.provider_chat_id)
          =(w.workspace_id,w.business_id,w.conversation_id,w.client_id,w.connection_id,w.chat_id)
        JOIN app.channel_connections route ON (route.workspace_id,route.business_id,route.id,route.provider)
          =(w.workspace_id,w.business_id,w.connection_id,'TELEGRAM')
        JOIN platform.messaging_jobs j ON (j.workspace_id,j.id,j.connection_id,j.kind)
          =(w.workspace_id,w.id,w.connection_id,'{KIND}')
        LEFT JOIN app.outbox_events b ON (b.workspace_id,b.id,b.connection_id,b.kind,b.message_id)
          =(j.workspace_id,j.outbox_id,j.connection_id,j.kind,w.message_id)
        CROSS JOIN LATERAL platform.payment_hold_warning_source(w) a
        JOIN app.outbox_events link ON (link.workspace_id,link.id,link.status)
          =(a.workspace_id,a.outbox_id,'SENT')
        WHERE (w.workspace_id,w.business_id,w.owner_user_account_id)=(ws,business,actor)
          AND a.id IS NOT NULL AND w.due_at<=platform.payment_hold_warning_now() AND w.expires_at>platform.payment_hold_warning_now()
      )
      SELECT coalesce(jsonb_agg(jsonb_build_object('id',id,'kind','PAYMENT_HOLD_WARNING','reason',reason,
        'route_detail',CASE WHEN reason='ROUTE_UNAVAILABLE' THEN coalesce(route_detail,refused,'UNAVAILABLE') ELSE reason END,
        'conversation_id',conversation_id,'client_id',client_id,'hold_id',hold_id,'obligation_id',obligation_id,
        'source_outbox_id',link_outbox_id,'assignee_user_account_id',owner_user_account_id) ORDER BY due_at,id),'[]'::jsonb)
      FROM visible WHERE reason IS NOT NULL
    $$""",
}


def dependencies():
    from pathlib import Path

    from alembic.script import ScriptDirectory

    scripts = op.get_context().script or ScriptDirectory(str(Path(__file__).resolve().parents[1]))
    previous = scripts.get_revision(down_revision).module
    followup, reminder, profile, callers, before, checkout, delivery, paid = previous.dependencies()
    changed = previous.changed_functions(before, checkout.replace)
    profile, callers = previous.schema_sql(followup, profile, callers, changed)
    policy, _, _, _, kernel, replace, _, _, _ = followup.dependencies()
    current = kernel | followup.changed_functions(policy, reminder, kernel, replace) | changed
    current[CLAIM] = scripts.get_revision("0015").module.replacements()[CLAIM]
    current[followup.TASKS] = followup.FUNCTIONS[followup.TASKS]
    return previous, followup, reminder, profile, callers, current, checkout, delivery, paid


def replacements(followup, reminder, current, replace):
    kinds = f"'{reminder.KIND}','{followup.KIND}'"
    updated = {
        name: sql.replace(kinds, f"{kinds},'{KIND}'")
        for name, sql in current.items()
        if kinds in sql
    }
    updated[FINISH] = replace(
        updated[FINISH],
        f"IF j.kind='{followup.KIND}' AND p_outcome='NOT_SENT_RETRYABLE'",
        f"IF j.kind IN ('{followup.KIND}','{KIND}') AND p_outcome='NOT_SENT_RETRYABLE'",
    )
    updated[RECOVER] = replace(
        updated[RECOVER],
        f"'{reminder.KIND}') THEN SELECT status INTO state",
        f"'{reminder.KIND}','{KIND}') THEN SELECT status INTO state",
    )
    updated[reminder.LINK] = replace(
        updated[reminder.LINK],
        "            AND b.kind=OLD.kind AND f.skip_reason IS NULL))",
        """            AND b.kind=OLD.kind AND f.skip_reason IS NULL)
        OR EXISTS(SELECT 1 FROM platform.payment_hold_warnings w JOIN app.outbox_events b
          ON (b.workspace_id,b.message_id,b.connection_id,b.id)=(w.workspace_id,w.message_id,w.connection_id,NEW.outbox_id)
          WHERE (w.workspace_id,w.id,w.connection_id)=(OLD.workspace_id,OLD.id,OLD.connection_id)
            AND b.kind=OLD.kind AND w.skip_reason IS NULL))""",
    )
    updated[MATERIAL] = replace(
        updated[MATERIAL],
        """            WHERE (f.workspace_id,f.message_id,f.connection_id)=(NEW.workspace_id,NEW.id,NEW.connection_id)
          ) THEN RETURN NEW; END IF;""",
        """            WHERE (f.workspace_id,f.message_id,f.connection_id)=(NEW.workspace_id,NEW.id,NEW.connection_id)
          ) OR EXISTS(SELECT 1 FROM platform.payment_hold_warnings w
            WHERE (w.workspace_id,w.message_id,w.connection_id)=(NEW.workspace_id,NEW.id,NEW.connection_id)
          ) THEN RETURN NEW; END IF;""",
    )
    updated[CLAIM] = replace(
        current[CLAIM],
        "        BEGIN\n          SELECT * INTO j FROM platform.messaging_jobs",
        """        IF p_until IS NULL AND p_at IS NULL THEN PERFORM platform.payment_hold_warning_plan(); END IF;
        BEGIN
          SELECT * INTO j FROM platform.messaging_jobs""",
    )
    updated[followup.TASKS] = replace(
        current[followup.TASKS],
        "      ),'[]'::jsonb);",
        "      ),'[]'::jsonb)||platform.payment_hold_warning_tasks(ws,p_business,actor);",
    )
    return {
        name: sql.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)
        for name, sql in updated.items()
    }


def constraints(previous, followup, reminder, checkout, delivery, paid, forward):
    reminders = f"'{reminder.KIND}','{followup.KIND}'"
    if forward:
        reminders += f",'{KIND}'"
    for (table, name), constraint in delivery.KERNEL_CHECKS_0028.items():
        constraint = constraint.replace(
            "'SEND_AI_PHOTO'",
            f"'SEND_AI_PHOTO','SEND_QUOTE_TEXT','{checkout.KIND}','{paid.SEND_KIND}'",
        )
        if name == "messaging_jobs_kind_check":
            constraint = constraint.replace(
                "'ESCALATION_TIMER'", f"'ESCALATION_TIMER','{paid.APPLY_KIND}'"
            ).replace(f"'{paid.SEND_KIND}'", f"'{paid.SEND_KIND}',{reminders},'{previous.KIND}'")
        elif name == "messaging_jobs_check":
            constraint = constraint.replace(
                "OR (kind='ESCALATION_TIMER'",
                f"OR (kind IN ('{paid.APPLY_KIND}','{previous.KIND}')"
                " AND inbox_id IS NULL AND outbox_id IS NULL AND file_id IS NULL "
                "AND turn_id IS NULL AND escalation_id IS NULL AND id=correlation_id) OR (kind='ESCALATION_TIMER'",
            )
            constraint = checkout.replace(
                constraint,
                "(kind='FETCH_IMAGE'",
                f"(kind IN ({reminders}) AND inbox_id IS NULL AND file_id IS NULL AND turn_id IS NULL "
                "AND id=correlation_id) OR (kind='FETCH_IMAGE'",
            )
        else:
            constraint = constraint.replace(
                f"'{paid.SEND_KIND}'", f"'{paid.SEND_KIND}',{reminders}"
            )
        op.execute(
            f"ALTER TABLE {table} DROP CONSTRAINT {name}, ADD CONSTRAINT {name} {constraint}"
        )


def schema_sql(previous, profile, callers, changed):
    import hashlib

    new_callers = {
        name: sql.replace(previous.PROFILE, PROFILE).replace("'0048'", "'0049'")
        for name, sql in callers.items()
    }
    rows = []
    for signature, sql in (FUNCTIONS | changed | {previous.PROFILE: profile} | new_callers).items():
        header, body, _ = sql.split("$$")
        old = re.search(r"\('" + re.escape(signature) + r"',[a-f0-9'\w,]+\),", profile)
        if old is not None:
            profile = profile[: old.start()] + profile[old.end() :]
        execute = signature in RUNTIME or (old is not None and old.group().endswith(",true),"))
        rows.append(
            f"('{signature}','{hashlib.sha256(body.encode()).hexdigest()}',"
            f"'{('plpgsql' if 'LANGUAGE plpgsql' in header else 'sql')}',"
            f"{str('SECURITY DEFINER' in header).lower()},"
            f"'{('s' if ' STABLE ' in header else 'v')}',{str(execute).lower()})"
        )
    columns = {
        POLICIES: "workspace_id,business_id,revision,enabled,lead_minutes,policy_timezone,quiet_start_minute,"
        "quiet_end_minute,min_interval_minutes,owner_user_account_id",
        GOALS: "workspace_id,business_id,id,obligation_id,hold_id,source_attempt_id,source_outbox_id,client_id,"
        "conversation_id,connection_id,chat_id,control_generation,policy_revision,owner_user_account_id,"
        "due_at,expires_at,message_id,dispatch_started_at,skip_reason,route_detail",
    }
    table_rows = "".join(
        f"('{table}',ARRAY[{','.join(map(repr, names.split(',')))}]::text[]),\n"
        for table, names in columns.items()
    )
    extra = len(FUNCTIONS) + 1
    return (
        profile.replace(previous.PROFILE, PROFILE, 1)
        .replace(" AS (VALUES ", " AS (VALUES " + ",\n".join(rows) + ",\n", 1)
        .replace(
            "columns_expected(table_name,column_names) AS (VALUES ",
            "columns_expected(table_name,column_names) AS (VALUES " + table_rows,
            1,
        )
        .replace("FROM functions)=545", f"FROM functions)={545 + extra}")
        .replace("FROM expected)=544", f"FROM expected)={544 + extra}")
        .replace("FROM tables)=120", "FROM tables)=122")
        .replace("FROM columns_expected)=120", "FROM columns_expected)=122")
        .replace(
            "FROM tables WHERE name IN (", f"FROM tables WHERE name IN ('{POLICIES}','{GOALS}',", 1
        )
        .replace("'0048'", "'0049'")
        .replace(previous.NONFUNCTION, NONFUNCTION),
        new_callers,
    )


def upgrade():
    previous, followup, reminder, profile, callers, current, checkout, delivery, paid = (
        dependencies()
    )
    changed = replacements(followup, reminder, current, checkout.replace)
    for table, sql in TABLES.items():
        op.execute(sql)
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY payment_hold_warning_migrator ON {table} TO asm_migrator USING(true) WITH CHECK(true)"
        )
        op.execute(f"REVOKE ALL ON {table} FROM PUBLIC,asm_runtime")
    op.execute(INDEX)
    for signature, sql in FUNCTIONS.items():
        op.execute(sql)
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC,asm_runtime")
        if signature in RUNTIME:
            op.execute(f"GRANT EXECUTE ON FUNCTION {signature} TO asm_runtime")
    for sql in changed.values():
        op.execute(sql)
    constraints(previous, followup, reminder, checkout, delivery, paid, True)
    new_profile, new_callers = schema_sql(previous, profile, callers, changed)
    for sql in new_callers.values():
        op.execute(sql)
    op.execute(new_profile)
    op.execute(f"REVOKE ALL ON FUNCTION {PROFILE} FROM PUBLIC,asm_runtime")


def downgrade():
    previous, followup, reminder, _, callers, current, checkout, delivery, paid = dependencies()
    op.execute(
        f"LOCK TABLE platform.messaging_jobs,app.outbox_events,{GOALS},{POLICIES} IN ACCESS EXCLUSIVE MODE"
    )
    op.execute(f"""DO $$ BEGIN
      IF EXISTS(SELECT 1 FROM {POLICIES}) OR EXISTS(SELECT 1 FROM {GOALS})
        OR EXISTS(SELECT 1 FROM platform.messaging_jobs WHERE kind='{KIND}')
        OR EXISTS(SELECT 1 FROM app.outbox_events WHERE kind='{KIND}')
      THEN RAISE EXCEPTION 'PAYMENT_HOLD_WARNING_DURABLE_DATA' USING ERRCODE='55000'; END IF;
    END $$""")
    for sql in callers.values():
        op.execute(sql)
    op.execute(f"DROP FUNCTION {PROFILE}")
    constraints(previous, followup, reminder, checkout, delivery, paid, False)
    for signature in replacements(followup, reminder, current, checkout.replace):
        op.execute(current[signature].replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1))
    for signature in reversed(FUNCTIONS):
        op.execute(f"DROP FUNCTION {signature}")
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE {table}")
