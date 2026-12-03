"""Schedule one TEST reminder for each confirmed Appointment."""

import hashlib
import re

from alembic import op

revision = "0045"
down_revision = "0044"
branch_labels = None
depends_on = None

KIND = "SEND_APPOINTMENT_REMINDER"
POLICIES = "platform.appointment_reminder_policies"
INTENTS = "platform.appointment_reminders"
PROFILE = "platform.appointment_reminder_schema_profile()"
NONFUNCTION = "f017908eef8c96a79b07e837d1dbe15cf5bd3ec74a1e52590327a7c2629c988a"
NOW = "platform.appointment_reminder_now()"
RECIPIENT = "platform.appointment_reminder_recipient(app.appointments)"
QUEUE = "platform.appointment_reminder_queue()"
LINK = "platform.appointment_reminder_outbox_identity()"
BLOCK = (
    "platform.appointment_reminder_block(platform.messaging_jobs,platform.appointment_reminders)"
)
PROBE = "platform.appointment_reminder_probe(uuid,uuid)"
SEND = "platform.appointment_reminder_begin(uuid,uuid,bigint,bigint,jsonb)"
REVIEW = "platform.appointment_reminder_review(uuid,uuid)"
RUNTIME = (PROBE, SEND, REVIEW)

TABLES = {
    POLICIES: r"""CREATE TABLE platform.appointment_reminder_policies (
      workspace_id uuid NOT NULL, business_id uuid NOT NULL,
      revision integer NOT NULL CHECK(revision>0), enabled boolean NOT NULL DEFAULT false,
      lead_minutes integer NOT NULL CHECK(lead_minutes BETWEEN 1 AND 10080),
      late_minutes integer NOT NULL CHECK(late_minutes BETWEEN 1 AND lead_minutes),
      owner_user_account_id uuid NOT NULL,
      PRIMARY KEY(workspace_id,business_id),
      FOREIGN KEY(workspace_id,business_id) REFERENCES app.businesses(workspace_id,id),
      FOREIGN KEY(workspace_id,owner_user_account_id)
        REFERENCES platform.workspace_memberships(workspace_id,user_account_id)
    )""",
    INTENTS: r"""CREATE TABLE platform.appointment_reminders (
      workspace_id uuid NOT NULL, business_id uuid NOT NULL, id uuid NOT NULL,
      appointment_id uuid NOT NULL, session_id uuid NOT NULL, allocation_id uuid NOT NULL,
      client_id uuid NOT NULL, identity_id uuid NOT NULL, conversation_id uuid NOT NULL,
      connection_id uuid NOT NULL, chat_id text NOT NULL, control_generation bigint NOT NULL CHECK(control_generation>0),
      policy_revision integer NOT NULL CHECK(policy_revision>0), owner_user_account_id uuid NOT NULL,
      visit_start timestamptz NOT NULL, timezone text NOT NULL,
      due_at timestamptz NOT NULL, expires_at timestamptz NOT NULL,
      message_id uuid, skip_reason text CHECK(skip_reason IN
        ('CANCELLED','EXPIRED','POLICY_CHANGED','RECIPIENT_MISMATCH','HUMAN_REVIEW','CONTROL_CHANGED','ROUTE_UNAVAILABLE')),
      PRIMARY KEY(workspace_id,id),
      UNIQUE(workspace_id,business_id,appointment_id),
      UNIQUE(workspace_id,message_id),
      FOREIGN KEY(workspace_id,business_id,appointment_id) REFERENCES app.appointments(workspace_id,business_id,id),
      FOREIGN KEY(workspace_id,conversation_id,client_id,connection_id,chat_id)
        REFERENCES app.conversations(workspace_id,id,client_id,connection_id,provider_chat_id),
      FOREIGN KEY(workspace_id,identity_id,client_id) REFERENCES app.client_identities(workspace_id,id,client_id),
      FOREIGN KEY(workspace_id,owner_user_account_id)
        REFERENCES platform.workspace_memberships(workspace_id,user_account_id),
      FOREIGN KEY(workspace_id,id) REFERENCES platform.messaging_jobs(workspace_id,id) DEFERRABLE INITIALLY DEFERRED,
      FOREIGN KEY(workspace_id,message_id) REFERENCES app.messages(workspace_id,id) DEFERRABLE INITIALLY DEFERRED,
      CHECK(isfinite(due_at) AND due_at<expires_at AND expires_at<=visit_start AND isfinite(visit_start))
    )""",
}

FUNCTIONS = {
    NOW: r"""CREATE FUNCTION platform.appointment_reminder_now()
    RETURNS timestamptz LANGUAGE sql VOLATILE SET search_path=pg_catalog,pg_temp AS $$ SELECT clock_timestamp() $$""",
    RECIPIENT: r"""CREATE FUNCTION platform.appointment_reminder_recipient(a app.appointments)
    RETURNS app.conversations LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
      SELECT c.* FROM app.service_sessions s
      JOIN app.service_orders o ON (o.workspace_id,o.id)=(s.workspace_id,s.order_id)
      JOIN app.service_requests q ON (q.workspace_id,q.id)=(o.workspace_id,o.request_id)
      LEFT JOIN app.reservation_holds h ON (h.workspace_id,h.business_id,h.id)=(a.workspace_id,a.business_id,a.hold_id)
      JOIN app.availability_options x
        ON (x.workspace_id,x.business_id,x.id)=(a.workspace_id,a.business_id,coalesce(h.option_id,a.reschedule_option_id))
      JOIN app.availability_offers f ON (f.workspace_id,f.business_id,f.id)=(x.workspace_id,x.business_id,x.offer_id)
      JOIN app.conversations c
        ON (c.workspace_id,c.business_id,c.id,c.client_id)=(f.workspace_id,f.business_id,f.conversation_id,f.client_id)
      JOIN app.client_identities i ON (i.workspace_id,i.id,i.client_id)=(c.workspace_id,c.identity_id,c.client_id)
      JOIN app.channel_connections cc
        ON (cc.workspace_id,cc.business_id,cc.id,cc.provider)=(c.workspace_id,c.business_id,c.connection_id,i.provider)
      WHERE (s.workspace_id,s.id)=(a.workspace_id,a.session_id)
        AND (q.business_id,q.conversation_id,q.client_id)=(a.business_id,c.id,c.client_id)
        AND (f.session_id,f.resource_id,f.order_id,f.request_id)=(s.id,a.resource_id,o.id,q.id)
        AND (x.visit_start,f.timezone)=(a.visit_start,a.timezone)
        AND (cc.provider<>'TELEGRAM' OR i.external_user_id=c.provider_chat_id)
    $$""",
    QUEUE: r"""CREATE FUNCTION platform.appointment_reminder_queue()
    RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE p platform.appointment_reminder_policies%ROWTYPE; c app.conversations%ROWTYPE;
      goal uuid:=uuidv7(); due timestamptz; useful_until timestamptz;
    BEGIN
      IF current_database() NOT IN ('asm_test','asm_local') OR NEW.status<>'CONFIRMED' THEN RETURN NEW; END IF;
      SELECT * INTO p FROM platform.appointment_reminder_policies
        WHERE (workspace_id,business_id)=(NEW.workspace_id,NEW.business_id) AND enabled FOR SHARE;
      IF NOT FOUND THEN RETURN NEW; END IF;
      due:=NEW.visit_start-make_interval(mins=>p.lead_minutes);
      useful_until:=least(NEW.visit_start,due+make_interval(mins=>p.late_minutes));
      IF due<=NEW.confirmed_at THEN RETURN NEW; END IF;
      c:=platform.appointment_reminder_recipient(NEW);
      IF c.id IS NULL THEN RETURN NEW; END IF;
      INSERT INTO platform.appointment_reminders(
        workspace_id,business_id,id,appointment_id,session_id,allocation_id,client_id,identity_id,
        conversation_id,connection_id,chat_id,control_generation,policy_revision,owner_user_account_id,
        visit_start,timezone,due_at,expires_at)
      VALUES(NEW.workspace_id,NEW.business_id,goal,NEW.id,NEW.session_id,NEW.allocation_id,c.client_id,c.identity_id,
        c.id,c.connection_id,c.provider_chat_id,c.control_generation,p.revision,p.owner_user_account_id,
        NEW.visit_start,NEW.timezone,due,useful_until)
      ON CONFLICT (workspace_id,business_id,appointment_id) DO NOTHING;
      IF FOUND THEN
        INSERT INTO platform.messaging_jobs(workspace_id,id,connection_id,kind,available_at,correlation_id)
          VALUES(NEW.workspace_id,goal,c.connection_id,'SEND_APPOINTMENT_REMINDER',due,goal);
      END IF;
      RETURN NEW;
    END $$""",
    LINK: r"""CREATE FUNCTION platform.appointment_reminder_outbox_identity()
    RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
    BEGIN
      IF NEW.outbox_id IS NOT DISTINCT FROM OLD.outbox_id THEN RETURN NEW; END IF;
      IF OLD.kind='SEND_APPOINTMENT_REMINDER' AND OLD.outbox_id IS NULL AND NEW.outbox_id IS NOT NULL
        AND OLD.status='RUNNING' AND NEW.status='RUNNING'
        AND EXISTS(SELECT 1 FROM platform.appointment_reminders r JOIN app.outbox_events b
          ON (b.workspace_id,b.message_id,b.connection_id,b.id)=(r.workspace_id,r.message_id,r.connection_id,NEW.outbox_id)
          WHERE (r.workspace_id,r.id,r.connection_id)=(OLD.workspace_id,OLD.id,OLD.connection_id)
            AND b.kind=OLD.kind AND r.skip_reason IS NULL)
      THEN RETURN NEW; END IF;
      RAISE EXCEPTION 'immutable messaging identity' USING ERRCODE='23514';
    END $$""",
    BLOCK: r"""CREATE FUNCTION platform.appointment_reminder_block(
      j platform.messaging_jobs,r platform.appointment_reminders
    ) RETURNS text LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
    DECLARE booking app.appointments%ROWTYPE; c app.conversations%ROWTYPE; recipient app.conversations%ROWTYPE;
      route_live boolean; rights_present boolean; policy_live boolean; moment timestamptz;
    BEGIN
      IF current_database() NOT IN ('asm_test','asm_local') OR j.kind<>'SEND_APPOINTMENT_REMINDER'
        OR (r.workspace_id,r.id,r.connection_id) IS DISTINCT FROM (j.workspace_id,j.id,j.connection_id)
        THEN RETURN 'RECIPIENT_MISMATCH'; END IF;
      PERFORM 1 FROM app.businesses WHERE (workspace_id,id,status)=(r.workspace_id,r.business_id,'ACTIVE') FOR SHARE;
      IF NOT FOUND THEN RETURN 'POLICY_CHANGED'; END IF;
      PERFORM 1 FROM app.channel_connections cc
        WHERE (cc.workspace_id,cc.business_id,cc.id,cc.provider,cc.status)
          =(r.workspace_id,r.business_id,r.connection_id,'TELEGRAM','ACTIVE')
          AND EXISTS(SELECT 1 FROM platform.channel_routes q
            WHERE (q.workspace_id,q.connection_id,q.provider,q.bot_identity,q.route_key)
              =(cc.workspace_id,cc.id,cc.provider,cc.bot_identity,cc.external_connection_id))
        FOR SHARE;
      route_live:=FOUND;
      PERFORM platform.messaging_lock_billing_workspace(r.workspace_id);
      PERFORM 1 FROM platform.telegram_connection_state
        WHERE (workspace_id,connection_id)=(r.workspace_id,r.connection_id) FOR NO KEY UPDATE;
      rights_present:=FOUND;
      SELECT * INTO c FROM app.conversations
        WHERE (workspace_id,business_id,id,client_id,identity_id,connection_id,provider_chat_id)
          =(r.workspace_id,r.business_id,r.conversation_id,r.client_id,r.identity_id,r.connection_id,r.chat_id)
        FOR NO KEY UPDATE;
      IF NOT FOUND THEN RETURN 'RECIPIENT_MISMATCH'; END IF;

      -- Use the calendar's own lock. A committed cancellation wins before dispatch.
      PERFORM 1 FROM app.scheduling_resources
        WHERE (workspace_id,business_id)=(r.workspace_id,r.business_id) FOR UPDATE;
      SELECT a.* INTO booking FROM app.appointments a
      JOIN app.resource_allocations l
        ON (l.workspace_id,l.business_id,l.resource_id,l.id,l.session_id)
          =(a.workspace_id,a.business_id,a.resource_id,a.allocation_id,a.session_id)
      WHERE (a.workspace_id,a.business_id,a.id,a.session_id,a.allocation_id,a.status,a.visit_start,a.timezone)
        =(r.workspace_id,r.business_id,r.appointment_id,r.session_id,r.allocation_id,'CONFIRMED',r.visit_start,r.timezone)
        AND l.kind='APPOINTMENT' AND l.released_at IS NULL;
      IF NOT FOUND THEN RETURN 'CANCELLED'; END IF;
      recipient:=platform.appointment_reminder_recipient(booking);
      IF (recipient.id,recipient.client_id,recipient.identity_id,recipient.connection_id,recipient.provider_chat_id)
        IS DISTINCT FROM (c.id,c.client_id,c.identity_id,c.connection_id,c.provider_chat_id)
        THEN RETURN 'RECIPIENT_MISMATCH'; END IF;

      PERFORM 1 FROM platform.appointment_reminder_policies
        WHERE (workspace_id,business_id,revision,owner_user_account_id)
          =(r.workspace_id,r.business_id,r.policy_revision,r.owner_user_account_id) AND enabled FOR SHARE;
      policy_live:=FOUND;
      moment:=platform.appointment_reminder_now();
      IF NOT policy_live THEN RETURN 'POLICY_CHANGED'; END IF;
      IF moment<r.due_at OR moment>=r.expires_at THEN RETURN 'EXPIRED'; END IF;
      IF c.control_mode='HUMAN' THEN RETURN 'HUMAN_REVIEW'; END IF;
      IF c.control_generation<>r.control_generation THEN RETURN 'CONTROL_CHANGED'; END IF;
      IF NOT route_live OR NOT rights_present OR platform.messaging_manual_send_allowed(r.workspace_id) IS NOT TRUE
        OR platform.human_context_admission(r.workspace_id,c.id,NULL) IS DISTINCT FROM 'CURRENT'
        THEN RETURN 'ROUTE_UNAVAILABLE'; END IF;
      RETURN NULL;
    EXCEPTION WHEN SQLSTATE 'P2301' THEN RETURN 'ROUTE_UNAVAILABLE';
    END $$""",
    PROBE: r"""CREATE FUNCTION platform.appointment_reminder_probe(p_job uuid,p_claim uuid)
    RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE j platform.messaging_jobs%ROWTYPE:=platform.messaging_guard(p_job,p_claim);
      r platform.appointment_reminders%ROWTYPE; s platform.telegram_connection_state%ROWTYPE;
    BEGIN
      IF j.kind<>'SEND_APPOINTMENT_REMINDER' THEN RAISE EXCEPTION 'STALE_CLAIM' USING ERRCODE='P2001'; END IF;
      SELECT * INTO STRICT r FROM platform.appointment_reminders WHERE (workspace_id,id)=(j.workspace_id,j.id);
      IF r.skip_reason IS NOT NULL OR platform.appointment_reminder_block(j,r) IS NOT NULL THEN RETURN NULL; END IF;
      PERFORM platform.messaging_guard(p_job,p_claim);
      SELECT * INTO STRICT s FROM platform.telegram_connection_state
        WHERE (workspace_id,connection_id)=(r.workspace_id,r.connection_id);
      UPDATE platform.messaging_jobs SET telegram_probe_claim=p_claim,
        telegram_probe_generation=s.generation,telegram_probe_version=s.observation_version WHERE id=j.id;
      RETURN platform.telegram_probe_json(s);
    END $$""",
    SEND: r"""CREATE FUNCTION platform.appointment_reminder_begin(
      p_job uuid,p_claim uuid,p_generation bigint,p_version bigint,p_observation jsonb
    ) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE j platform.messaging_jobs%ROWTYPE:=platform.messaging_guard(p_job,p_claim);
      r platform.appointment_reminders%ROWTYPE; s platform.telegram_connection_state%ROWTYPE;
      conn app.channel_connections%ROWTYPE; body text; blocked text; observation jsonb;
      dispatch uuid:=gen_random_uuid(); box uuid;
    BEGIN
      IF j.kind<>'SEND_APPOINTMENT_REMINDER' THEN RAISE EXCEPTION 'STALE_CLAIM' USING ERRCODE='P2001'; END IF;
      SELECT * INTO STRICT r FROM platform.appointment_reminders WHERE (workspace_id,id)=(j.workspace_id,j.id);
      blocked:=coalesce(r.skip_reason,platform.appointment_reminder_block(j,r));
      PERFORM platform.messaging_guard(p_job,p_claim);
      IF blocked IS NULL THEN
        IF p_observation IS NOT NULL THEN
          IF (j.telegram_probe_claim,j.telegram_probe_generation,j.telegram_probe_version)
            IS DISTINCT FROM (p_claim,p_generation,p_version)
            THEN RAISE EXCEPTION 'STALE_CLAIM' USING ERRCODE='P2001'; END IF;
          SELECT * INTO STRICT s FROM platform.telegram_connection_state
            WHERE (workspace_id,connection_id)=(r.workspace_id,r.connection_id);
          -- Another job refreshed this connection after our probe. No external
          -- message was attempted; retry with a new observation of this route.
          IF (s.generation,s.observation_version) IS DISTINCT FROM (p_generation,p_version) THEN
            RETURN jsonb_build_object('code','UNAVAILABLE','status',
              platform.messaging_reschedule(j.id,'DEPENDENCY_UNAVAILABLE',true)->>'status');
          END IF;
          observation:=platform.telegram_save_observation(r.workspace_id,r.connection_id,p_generation,p_version,p_observation);
        END IF;
        IF observation->>'code' IS DISTINCT FROM 'OBSERVED'
          OR platform.telegram_can_send(r.workspace_id,r.connection_id,r.conversation_id,true) IS NOT TRUE
          THEN blocked:='ROUTE_UNAVAILABLE'; END IF;
        IF platform.appointment_reminder_now()>=r.expires_at THEN blocked:='EXPIRED'; END IF;
      END IF;
      IF blocked IS NOT NULL THEN
        UPDATE platform.appointment_reminders SET skip_reason=blocked WHERE (workspace_id,id)=(r.workspace_id,r.id);
        PERFORM platform.messaging_reschedule(j.id,'NOT_ALLOWED',false);
        RETURN jsonb_build_object('code','NOT_ALLOWED','status','FAILED');
      END IF;

      SELECT * INTO STRICT conn FROM app.channel_connections
        WHERE (workspace_id,business_id,id,provider)=(r.workspace_id,r.business_id,r.connection_id,'TELEGRAM');
      -- The appointment and allocation were checked under the resource lock.
      body:='Напоминание о визите: '||to_char(r.visit_start AT TIME ZONE r.timezone,'DD.MM.YYYY HH24:MI')||
        ' ('||r.timezone||').';
      IF j.outbox_id IS NULL THEN
        box:=uuidv7();
        r.message_id:=uuidv7();
        UPDATE platform.appointment_reminders SET message_id=r.message_id WHERE (workspace_id,id)=(r.workspace_id,r.id);
        INSERT INTO app.messages(workspace_id,id,conversation_id,connection_id,provider_chat_id,
          direction,content_type,text,occurred_at)
          VALUES(r.workspace_id,r.message_id,r.conversation_id,r.connection_id,r.chat_id,
            'OUTBOUND','TEXT',body,clock_timestamp());
        INSERT INTO app.outbox_events(workspace_id,id,connection_id,message_id,kind)
          VALUES(r.workspace_id,box,r.connection_id,r.message_id,j.kind);
        UPDATE platform.messaging_jobs SET outbox_id=box WHERE id=j.id;
      ELSE
        SELECT b.id INTO STRICT box FROM app.outbox_events b JOIN app.messages m
          ON (m.workspace_id,m.id,m.conversation_id,m.connection_id,m.provider_chat_id,m.direction,m.content_type,m.text)
            =(r.workspace_id,r.message_id,r.conversation_id,r.connection_id,r.chat_id,'OUTBOUND','TEXT',body)
          WHERE (b.workspace_id,b.id,b.connection_id,b.message_id,b.kind,b.status)
            =(r.workspace_id,j.outbox_id,r.connection_id,r.message_id,j.kind,'PENDING');
      END IF;
      UPDATE app.outbox_events SET status='DISPATCHING',attempt_id=dispatch,error_code=NULL,version=version+1
        WHERE (workspace_id,id)=(r.workspace_id,box);
      RETURN jsonb_build_object('code','PERMITTED','appointment_reminder',true,'job_id',j.id,'claim_token',p_claim,
        'attempt_id',dispatch,'workspace_id',r.workspace_id,'connection_id',r.connection_id,'provider',conn.provider,
        'bot_identity',conn.bot_identity,'external_connection_id',conn.external_connection_id,'chat_id',r.chat_id,'text',body);
    END $$""",
    REVIEW: r"""CREATE FUNCTION platform.appointment_reminder_review(p_business uuid,p_appointment uuid)
    RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE ws uuid:=platform.scheduling_owner_scope(p_business,'schedule');
    BEGIN
      RETURN (SELECT jsonb_build_object('id',r.id,'appointment_id',r.appointment_id,'session_id',r.session_id,
          'conversation_id',r.conversation_id,'assignee_user_account_id',r.owner_user_account_id,
          'visit_start',r.visit_start,'timezone',r.timezone,'reason',
          CASE WHEN b.status='UNKNOWN' THEN 'UNKNOWN'
               ELSE coalesce(r.skip_reason,'ROUTE_UNAVAILABLE') END)
        FROM platform.appointment_reminders r
        JOIN app.appointments a ON (a.workspace_id,a.business_id,a.id)=(r.workspace_id,r.business_id,r.appointment_id)
        JOIN platform.messaging_jobs j ON (j.workspace_id,j.id)=(r.workspace_id,r.id)
        LEFT JOIN app.outbox_events b ON (b.workspace_id,b.id)=(j.workspace_id,j.outbox_id)
        WHERE (r.workspace_id,r.business_id,r.appointment_id)=(ws,p_business,p_appointment)
          AND r.owner_user_account_id=nullif(current_setting('asm.actor_id',true),'')::uuid
          AND (b.status='UNKNOWN' OR (a.status='CONFIRMED' AND r.expires_at>platform.appointment_reminder_now()
            AND (r.skip_reason IN ('ROUTE_UNAVAILABLE','HUMAN_REVIEW')
                OR (b.status='FAILED' AND r.skip_reason IS NULL)))));
    END $$""",
}

JOB_IDENTITY = (
    "CREATE TRIGGER turn_job_identity BEFORE UPDATE ON platform.messaging_jobs FOR EACH ROW "
    "EXECUTE FUNCTION platform.messaging_immutable('workspace_id','id','connection_id','kind',"
    "'inbox_id','outbox_id','file_id','turn_id','turn_revision','step','correlation_id','escalation_id')"
)


def dependencies():
    from pathlib import Path

    from alembic.script import ScriptDirectory

    scripts = op.get_context().script or ScriptDirectory(str(Path(__file__).resolve().parents[1]))
    prior = scripts.get_revision(down_revision).module
    fiscal, profile, callers, _ = prior.dependencies()
    profile, callers = prior.schema_sql(fiscal, profile, callers)
    paid = scripts.get_revision("0041").module
    _, checkout, delivery, appointments, rescheduling, _, _ = paid.dependencies()
    _, kernel = paid.changed_functions(checkout, delivery, appointments, rescheduling)
    return prior, profile, callers, checkout, delivery, paid, kernel


def kernel_sql(checkout, delivery, paid, kernel):
    previous = {name: sql for name, sql in kernel.items() if name in delivery.KERNEL_FUNCTIONS_0028}
    updated = {
        name: sql.replace(f"'{paid.SEND_KIND}'", f"'{paid.SEND_KIND}','{KIND}'")
        for name, sql in previous.items()
    }
    preflight = "platform.turn_preflight(platform.messaging_jobs,boolean,boolean)"
    updated[preflight] = checkout.replace(
        updated[preflight],
        "IF j.kind='APPLY_PAID_HOLD' THEN RETURN;",
        f"IF j.kind='APPLY_PAID_HOLD' OR (j.kind='{KIND}' AND j.outbox_id IS NULL) THEN RETURN;",
    )
    material = "platform.turn_material()"
    updated[material] = checkout.replace(
        updated[material],
        "          ) THEN RETURN NEW; END IF;",
        """          ) OR EXISTS(SELECT 1 FROM platform.appointment_reminders r
            WHERE (r.workspace_id,r.message_id,r.connection_id)=(NEW.workspace_id,NEW.id,NEW.connection_id)
          ) THEN RETURN NEW; END IF;""",
    )
    return previous, updated


def kernel_constraints(delivery, checkout, paid, forward):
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
        if forward:
            if name == "messaging_jobs_check":
                constraint = checkout.replace(
                    constraint,
                    "(kind='FETCH_IMAGE'",
                    f"(kind='{KIND}' AND inbox_id IS NULL AND file_id IS NULL AND turn_id IS NULL "
                    "AND id=correlation_id) OR (kind='FETCH_IMAGE'",
                )
            else:
                constraint = constraint.replace(
                    f"'{paid.SEND_KIND}'", f"'{paid.SEND_KIND}','{KIND}'"
                )
        op.execute(
            f"ALTER TABLE {table} DROP CONSTRAINT {name}, ADD CONSTRAINT {name} {constraint}"
        )


def schema_sql(prior, profile, callers, kernel):
    new_callers = {
        name: sql.replace(prior.PROFILE, PROFILE).replace("'0044'", "'0045'")
        for name, sql in callers.items()
    }
    additions = []
    definitions = FUNCTIONS | kernel | {prior.PROFILE: profile} | new_callers
    for signature, sql in definitions.items():
        header, body, _ = sql.split("$$")
        old = re.search(r"\('" + re.escape(signature) + r"',[a-f0-9'\w,]+\),", profile)
        execute = signature in RUNTIME or (old is not None and old.group().endswith(",true),"))
        if old is not None:
            profile = profile[: old.start()] + profile[old.end() :]
        additions.append(
            f"('{signature}','{hashlib.sha256(body.encode()).hexdigest()}',"
            f"'{('plpgsql' if 'LANGUAGE plpgsql' in header else 'sql')}',"
            f"{str('SECURITY DEFINER' in header).lower()},"
            f"'{('s' if ' STABLE ' in header else 'v')}',{str(execute).lower()})"
        )
    columns = {
        POLICIES: "workspace_id,business_id,revision,enabled,lead_minutes,late_minutes,owner_user_account_id",
        INTENTS: "workspace_id,business_id,id,appointment_id,session_id,allocation_id,client_id,identity_id,"
        "conversation_id,connection_id,chat_id,control_generation,policy_revision,owner_user_account_id,"
        "visit_start,timezone,due_at,expires_at,message_id,skip_reason",
    }
    table_rows = "".join(
        f"('{name}',ARRAY[{','.join(map(repr, names.split(',')))}]::text[]),\n"
        for name, names in columns.items()
    )
    new_count = len(FUNCTIONS) + 1
    profile = (
        profile.replace(prior.PROFILE, PROFILE, 1)
        .replace(" AS (VALUES ", " AS (VALUES " + ",\n".join(additions) + ",\n", 1)
        .replace(
            "columns_expected(table_name,column_names) AS (VALUES ",
            "columns_expected(table_name,column_names) AS (VALUES " + table_rows,
            1,
        )
        .replace("FROM functions)=509", f"FROM functions)={509 + new_count}")
        .replace("FROM expected)=508", f"FROM expected)={508 + new_count}")
        .replace("FROM tables)=114", "FROM tables)=116")
        .replace("FROM columns_expected)=114", "FROM columns_expected)=116")
        .replace(
            "FROM tables WHERE name IN (",
            f"FROM tables WHERE name IN ('{POLICIES}','{INTENTS}',",
            1,
        )
        .replace("'0044'", "'0045'")
        .replace("ddb444ec56b76af1ed74b87f700c4b573c37b0e0a751f6a956225e3b81839ff6", NONFUNCTION)
    )
    return profile, new_callers


def upgrade():
    prior, profile, callers, checkout, delivery, paid, kernel = dependencies()
    _, changed = kernel_sql(checkout, delivery, paid, kernel)
    for name, ddl in TABLES.items():
        op.execute(ddl)
        op.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {name} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY appointment_reminder_migrator ON {name} TO asm_migrator USING(true) WITH CHECK(true)"
        )
        op.execute(f"REVOKE ALL ON {name} FROM PUBLIC,asm_runtime")
    for signature, sql in FUNCTIONS.items():
        op.execute(sql)
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC,asm_runtime")
        if signature in RUNTIME:
            op.execute(f"GRANT EXECUTE ON FUNCTION {signature} TO asm_runtime")

    kernel_constraints(delivery, checkout, paid, True)
    for sql in changed.values():
        op.execute(sql)
    op.execute("DROP TRIGGER turn_job_identity ON platform.messaging_jobs")
    op.execute(JOB_IDENTITY.replace("'outbox_id',", ""))
    op.execute(
        "CREATE TRIGGER appointment_reminder_outbox_identity BEFORE UPDATE ON platform.messaging_jobs "
        "FOR EACH ROW EXECUTE FUNCTION platform.appointment_reminder_outbox_identity()"
    )
    op.execute(
        "CREATE TRIGGER appointment_reminder_queue AFTER INSERT ON app.appointments FOR EACH ROW "
        "EXECUTE FUNCTION platform.appointment_reminder_queue()"
    )

    new_profile, new_callers = schema_sql(prior, profile, callers, changed)
    for sql in new_callers.values():
        op.execute(sql)
    op.execute(new_profile)
    op.execute(f"REVOKE ALL ON FUNCTION {PROFILE} FROM PUBLIC,asm_runtime")


def downgrade():
    _, _, callers, checkout, delivery, paid, kernel = dependencies()
    previous, _ = kernel_sql(checkout, delivery, paid, kernel)
    op.execute(
        f"LOCK TABLE app.appointments,platform.messaging_jobs,{INTENTS},{POLICIES} IN ACCESS EXCLUSIVE MODE"
    )
    op.execute(f"""DO $$ BEGIN
      IF EXISTS(SELECT 1 FROM {INTENTS}) OR EXISTS(SELECT 1 FROM {POLICIES})
        OR EXISTS(SELECT 1 FROM platform.messaging_jobs WHERE kind='{KIND}')
        THEN RAISE EXCEPTION 'APPOINTMENT_REMINDER_DURABLE_DATA' USING ERRCODE='55000';
      END IF;
    END $$""")
    for sql in callers.values():
        op.execute(sql)
    op.execute(f"DROP FUNCTION {PROFILE}")
    op.execute("DROP TRIGGER appointment_reminder_queue ON app.appointments")
    op.execute("DROP TRIGGER appointment_reminder_outbox_identity ON platform.messaging_jobs")
    op.execute("DROP TRIGGER turn_job_identity ON platform.messaging_jobs")
    op.execute(JOB_IDENTITY)
    for sql in previous.values():
        op.execute(sql)
    for signature in reversed(FUNCTIONS):
        op.execute(f"DROP FUNCTION {signature}")
    for name in reversed(TABLES):
        op.execute(f"DROP TABLE {name}")
    kernel_constraints(delivery, checkout, paid, False)
