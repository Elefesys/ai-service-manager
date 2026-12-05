"""One internal reminder for a current owner approval, sharing existing M3 timers."""

import hashlib
import re

from alembic import op

revision = "0048"
down_revision = "0047"
branch_labels = None
depends_on = None

KIND = "OWNER_DECISION_TIMER"
POLICIES = "platform.owner_decision_wait_policies"
WAITS = "platform.owner_decision_waits"
PROFILE = "platform.owner_decision_wait_schema_profile()"
NONFUNCTION = "e94ca58bcaad93a5a89caa7e64f6c6786af94c397058db7b3d8ce7a0e00ce953"

NOW = "platform.owner_decision_wait_now()"
M3_LINK = "platform.owner_decision_wait_escalation(app.approval_requests,app.service_requests,timestamptz)"
SCHEDULE = "platform.owner_decision_wait_schedule(app.approval_requests,uuid)"
QUEUE = "platform.owner_decision_wait_queue()"
WAKE = "platform.owner_decision_wait_wake()"
MARKS = "platform.owner_decision_wait_marks(app.approval_requests)"
M3_LINKED = "platform.owner_decision_wait_m3_linked(uuid,uuid)"
M3_APPROVAL = "platform.owner_decision_wait_m3_approval(uuid,uuid,timestamptz)"
EXECUTE = "platform.owner_decision_wait_execute(uuid,uuid)"
PREFLIGHT = "platform.turn_preflight(platform.messaging_jobs,boolean,boolean)"
TIMER = "platform.escalation_timer_execute(uuid,uuid)"
VIEW = "platform.approval_view(app.approval_requests,app.service_requests,timestamptz)"
DECORATE = "platform.intake_escalation_decorate(jsonb)"
LIST = "platform.escalation_list(integer,text,timestamptz,uuid)"
COMMAND = "platform.escalation_command(uuid,uuid,uuid,text,text,bigint,bigint,bigint,text)"
RUNTIME = (EXECUTE,)

# The assessment and the source run keep the service and the version that
# belonged to a withdrawn approval, even after the draft is edited.
BACKFILL = """WITH linked AS (
  SELECT a.workspace_id,a.id,a.created_at,least(a.expires_at,a.retired_at,r.decided_at) AS wait_end,
    CASE WHEN a.retired_reason='REVOKED' THEN previous.id
      ELSE platform.owner_decision_wait_escalation(a,d,statement_timestamp()) END AS escalation_id
  FROM app.approval_requests a
  JOIN app.service_requests d ON (d.workspace_id,d.id,d.business_id,d.conversation_id,d.client_id)
    =(a.workspace_id,a.request_id,a.business_id,a.conversation_id,a.client_id)
  LEFT JOIN app.owner_decisions r ON (r.workspace_id,r.approval_id)=(a.workspace_id,a.id)
  LEFT JOIN LATERAL (
    SELECT (array_agg(e.id))[1] AS id
    FROM platform.intake_escalation_links l
    JOIN app.escalations e ON (e.workspace_id,e.id,e.conversation_id,e.client_id)
      =(l.workspace_id,l.escalation_id,l.conversation_id,l.client_id)
    JOIN platform.ai_runs run ON (run.workspace_id,run.job_id,run.business_id,run.conversation_id,run.client_id)
      =(e.workspace_id,e.source_job_id,l.business_id,l.conversation_id,l.client_id)
    JOIN app.service_assessments s ON (s.workspace_id,s.id,s.business_id,s.request_id,s.request_revision)
      =(a.workspace_id,(a.basis->>'assessment_id')::uuid,a.business_id,a.request_id,a.request_revision)
    CROSS JOIN LATERAL (VALUES (coalesce(a.basis->'complex_work'->'source',a.basis->'intent_source'))) saved(source)
    WHERE a.retired_reason='REVOKED' AND a.retired_by=a.assignee_user_account_id
      AND (l.workspace_id,l.business_id,l.conversation_id,l.client_id)
        =(a.workspace_id,a.business_id,a.conversation_id,a.client_id)
      AND e.assignee_user_account_id=a.assignee_user_account_id
      AND e.created_at<=a.created_at AND a.created_at<least(e.completed_at,e.expires_at)
      AND l.summary->>'question'=a.basis->>'question' AND l.summary->>'service_id'=s.service_id
      AND EXISTS(SELECT 1 FROM jsonb_array_elements(run.snapshot->'members') member
        JOIN app.conversation_turn_messages t ON (t.workspace_id,t.turn_id,t.message_id)
          =(run.workspace_id,run.turn_id,(saved.source->>'message_id')::uuid)
        WHERE member->>'message_id'=saved.source->>'message_id' AND member->'current'->>'state'='VISIBLE'
          AND saved.source->>'source_version'=encode(sha256(convert_to(
            jsonb_build_array(member->'message_version',member->'current')::text,'UTF8')),'hex'))
      AND NOT EXISTS(SELECT 1 FROM app.service_requests other
        JOIN app.conversation_turn_messages t ON (t.workspace_id,t.turn_id)=(e.workspace_id,e.turn_id)
        WHERE (other.workspace_id,other.business_id,other.conversation_id,other.client_id)
          =(a.workspace_id,a.business_id,a.conversation_id,a.client_id) AND other.id<>a.request_id
          AND t.message_id IN (other.intent_message_id,(other.complex_work->'source'->>'message_id')::uuid))
    HAVING count(*)=1
  ) previous ON true
  WHERE current_database() IN ('asm_test','asm_local') AND (
    a.retired_reason='REVOKED' OR (
      r.id IS NULL AND platform.approval_validity(a,d,statement_timestamp())='CURRENT'))
)
INSERT INTO platform.owner_decision_waits(workspace_id,approval_id,escalation_id,
  m3_first_reminded_at,m3_second_reminded_at)
SELECT a.workspace_id,a.id,e.id,
  CASE WHEN e.first_reminded_at>=a.created_at AND e.first_reminded_at<a.wait_end THEN e.first_reminded_at END,
  CASE WHEN e.second_reminded_at>=a.created_at AND e.second_reminded_at<a.wait_end THEN e.second_reminded_at END
FROM linked a JOIN app.escalations e ON (e.workspace_id,e.id)=(a.workspace_id,a.escalation_id)"""

TABLES = {
    POLICIES: """CREATE TABLE platform.owner_decision_wait_policies (
      workspace_id uuid NOT NULL, business_id uuid NOT NULL,
      revision integer NOT NULL CHECK(revision>0), enabled boolean NOT NULL DEFAULT false,
      delay_minutes integer NOT NULL CHECK(delay_minutes BETWEEN 1 AND 1439),
      PRIMARY KEY(workspace_id,business_id),
      FOREIGN KEY(workspace_id,business_id) REFERENCES app.businesses(workspace_id,id)
    )""",
    WAITS: """CREATE TABLE platform.owner_decision_waits (
      workspace_id uuid NOT NULL, approval_id uuid NOT NULL, escalation_id uuid,
      policy_revision integer CHECK(policy_revision>0), due_at timestamptz CHECK(isfinite(due_at)),
      job_id uuid, reminded_at timestamptz CHECK(isfinite(reminded_at) AND reminded_at>=due_at),
      m3_first_reminded_at timestamptz CHECK(m3_first_reminded_at IS NULL
        OR (isfinite(m3_first_reminded_at) AND escalation_id IS NOT NULL)),
      m3_second_reminded_at timestamptz CHECK(m3_second_reminded_at IS NULL
        OR (isfinite(m3_second_reminded_at) AND escalation_id IS NOT NULL)),
      PRIMARY KEY(workspace_id,approval_id), UNIQUE(workspace_id,job_id),
      FOREIGN KEY(workspace_id,approval_id) REFERENCES app.approval_requests(workspace_id,id),
      FOREIGN KEY(workspace_id,escalation_id) REFERENCES app.escalations(workspace_id,id),
      FOREIGN KEY(workspace_id,job_id) REFERENCES platform.messaging_jobs(workspace_id,id) DEFERRABLE INITIALLY DEFERRED,
      CHECK((policy_revision IS NULL)=(due_at IS NULL)),
      CHECK(escalation_id IS NOT NULL OR due_at IS NOT NULL),
      CHECK(job_id IS NULL OR due_at IS NOT NULL),
      CHECK(reminded_at IS NULL OR job_id IS NOT NULL)
    )""",
}

INDEX = """CREATE INDEX owner_decision_wait_m3 ON platform.owner_decision_waits(workspace_id,escalation_id)
  WHERE escalation_id IS NOT NULL"""

FUNCTIONS = {
    NOW: """CREATE FUNCTION platform.owner_decision_wait_now()
    RETURNS timestamptz LANGUAGE sql VOLATILE SET search_path=pg_catalog,pg_temp AS $$ SELECT clock_timestamp() $$""",
    M3_LINK: """CREATE FUNCTION platform.owner_decision_wait_escalation(
      p app.approval_requests,d app.service_requests,moment timestamptz
    ) RETURNS uuid LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
      SELECT e.id FROM app.escalations e
      WHERE (e.workspace_id,e.conversation_id,e.client_id,e.assignee_user_account_id)
        =(p.workspace_id,p.conversation_id,p.client_id,p.assignee_user_account_id)
        AND e.id=platform.approval_related_escalation(d)
        AND platform.escalation_validity(e.workspace_id,e.id,moment)='CURRENT'
    $$""",
    M3_LINKED: """CREATE FUNCTION platform.owner_decision_wait_m3_linked(ws uuid,escalation uuid)
    RETURNS boolean LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
      SELECT EXISTS(SELECT 1 FROM platform.owner_decision_waits w
        WHERE (w.workspace_id,w.escalation_id)=(ws,escalation))
    $$""",
    SCHEDULE: f"""CREATE FUNCTION platform.owner_decision_wait_schedule(p app.approval_requests,connection uuid)
    RETURNS void LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
    DECLARE goal uuid; due timestamptz;
    BEGIN
      UPDATE platform.owner_decision_waits w SET job_id=uuidv7()
      WHERE (w.workspace_id,w.approval_id)=(p.workspace_id,p.id) AND w.job_id IS NULL
        AND w.due_at<p.expires_at AND platform.owner_decision_wait_now()<p.expires_at
        AND EXISTS(SELECT 1 FROM platform.owner_decision_wait_policies policy
          WHERE (policy.workspace_id,policy.business_id,policy.revision)
            =(p.workspace_id,p.business_id,w.policy_revision) AND policy.enabled)
        AND (w.escalation_id IS NULL OR EXISTS(SELECT 1 FROM app.escalations e
          WHERE (e.workspace_id,e.id)=(w.workspace_id,w.escalation_id) AND e.status<>'PENDING'
            AND e.first_reminded_at IS NULL AND e.second_reminded_at IS NULL))
      RETURNING w.job_id,w.due_at INTO goal,due;
      IF FOUND THEN
        INSERT INTO platform.messaging_jobs(workspace_id,id,connection_id,kind,available_at,correlation_id)
          VALUES(p.workspace_id,goal,connection,'{KIND}',due,goal);
      END IF;
    END $$""",
    QUEUE: """CREATE FUNCTION platform.owner_decision_wait_queue()
    RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE d app.service_requests%ROWTYPE; related uuid; connection uuid;
      policy platform.owner_decision_wait_policies%ROWTYPE; due timestamptz;
      first_mark timestamptz; second_mark timestamptz;
    BEGIN
      IF current_database() NOT IN ('asm_test','asm_local') THEN RETURN NEW; END IF;
      SELECT * INTO STRICT d FROM app.service_requests WHERE (workspace_id,id)=(NEW.workspace_id,NEW.request_id);
      related:=platform.owner_decision_wait_escalation(NEW,d,NEW.created_at);
      SELECT * INTO policy FROM platform.owner_decision_wait_policies
        WHERE (workspace_id,business_id)=(NEW.workspace_id,NEW.business_id) AND enabled FOR SHARE;
      IF FOUND THEN due:=NEW.created_at+make_interval(mins=>policy.delay_minutes); END IF;
      IF related IS NULL AND due IS NULL THEN RETURN NEW; END IF;
      -- Only the first approval inherits earlier marks from the same M3 question.
      SELECT e.first_reminded_at,e.second_reminded_at INTO first_mark,second_mark
        FROM app.escalations e WHERE (e.workspace_id,e.id)=(NEW.workspace_id,related)
          AND NOT platform.owner_decision_wait_m3_linked(NEW.workspace_id,related);
      INSERT INTO platform.owner_decision_waits(workspace_id,approval_id,escalation_id,policy_revision,due_at,
        m3_first_reminded_at,m3_second_reminded_at)
        VALUES(NEW.workspace_id,NEW.id,related,policy.revision,due,first_mark,second_mark);
      IF related IS NULL THEN
        SELECT connection_id INTO STRICT connection FROM app.conversations
          WHERE (workspace_id,id,business_id,client_id)=(NEW.workspace_id,NEW.conversation_id,NEW.business_id,NEW.client_id);
        PERFORM platform.owner_decision_wait_schedule(NEW,connection);
      END IF;
      RETURN NEW;
    END $$""",
    WAKE: """CREATE FUNCTION platform.owner_decision_wait_wake()
    RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE p app.approval_requests%ROWTYPE;
    BEGIN
      IF current_database() NOT IN ('asm_test','asm_local')
        OR NEW.first_reminded_at IS NOT NULL OR NEW.second_reminded_at IS NOT NULL
        THEN RETURN NEW; END IF;
      FOR p IN SELECT a.* FROM platform.owner_decision_waits w
        JOIN app.approval_requests a ON (a.workspace_id,a.id)=(w.workspace_id,w.approval_id)
        JOIN app.service_requests d ON (d.workspace_id,d.id,d.business_id,d.conversation_id,d.client_id)
          =(a.workspace_id,a.request_id,a.business_id,a.conversation_id,a.client_id)
        WHERE (w.workspace_id,w.escalation_id)=(NEW.workspace_id,NEW.id)
          AND w.due_at IS NOT NULL AND w.job_id IS NULL
          AND platform.approval_validity(a,d,platform.owner_decision_wait_now())='CURRENT'
          AND NOT EXISTS(SELECT 1 FROM app.owner_decisions r
            WHERE (r.workspace_id,r.approval_id)=(a.workspace_id,a.id))
      LOOP
        PERFORM platform.owner_decision_wait_schedule(p,NEW.connection_id);
      END LOOP;
      RETURN NEW;
    END $$""",
    MARKS: """CREATE FUNCTION platform.owner_decision_wait_marks(p app.approval_requests)
    RETURNS jsonb LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
      SELECT coalesce(jsonb_agg(jsonb_build_object('source',marks.source,'ordinal',marks.ordinal,
        'due_at',to_char(marks.due AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
        'recorded_at',to_char(marks.recorded AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'))
        ORDER BY marks.recorded,marks.ordinal),'[]'::jsonb)
      FROM platform.owner_decision_waits w
      LEFT JOIN app.escalations e ON (e.workspace_id,e.id,e.conversation_id,e.client_id,e.assignee_user_account_id)
        =(w.workspace_id,w.escalation_id,p.conversation_id,p.client_id,p.assignee_user_account_id)
      CROSS JOIN LATERAL (VALUES ('APPROVAL',1,w.due_at,w.reminded_at),
        ('ESCALATION',1,e.due_at,w.m3_first_reminded_at),
        ('ESCALATION',2,e.second_reminder_at,w.m3_second_reminded_at)) marks(source,ordinal,due,recorded)
      WHERE (w.workspace_id,w.approval_id)=(p.workspace_id,p.id) AND marks.recorded IS NOT NULL
    $$""",
    M3_APPROVAL: """CREATE FUNCTION platform.owner_decision_wait_m3_approval(ws uuid,escalation uuid,moment timestamptz)
    RETURNS uuid LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
      SELECT a.id FROM platform.owner_decision_waits w JOIN app.approval_requests a
        ON (a.workspace_id,a.id)=(w.workspace_id,w.approval_id)
        JOIN app.service_requests d ON (d.workspace_id,d.id,d.business_id,d.conversation_id,d.client_id)
          =(a.workspace_id,a.request_id,a.business_id,a.conversation_id,a.client_id)
        WHERE (w.workspace_id,w.escalation_id)=(ws,escalation)
          AND platform.approval_validity(a,d,moment)='CURRENT'
          AND NOT EXISTS(SELECT 1 FROM app.owner_decisions r
            WHERE (r.workspace_id,r.approval_id)=(a.workspace_id,a.id))
        ORDER BY a.id DESC LIMIT 1
    $$""",
    EXECUTE: f"""CREATE FUNCTION platform.owner_decision_wait_execute(p_job uuid,p_claim uuid)
    RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE j platform.messaging_jobs%ROWTYPE:=platform.messaging_guard(p_job,p_claim);
      w platform.owner_decision_waits%ROWTYPE; p app.approval_requests%ROWTYPE; d app.service_requests%ROWTYPE;
      moment timestamptz; owner_live boolean; policy_live boolean; recorded boolean:=false;
    BEGIN
      IF j.kind<>'{KIND}' THEN RAISE EXCEPTION 'INVALID_INPUT' USING ERRCODE='P2001'; END IF;
      SELECT * INTO STRICT w FROM platform.owner_decision_waits WHERE (workspace_id,job_id)=(j.workspace_id,j.id);
      SELECT * INTO STRICT p FROM app.approval_requests WHERE (workspace_id,id)=(w.workspace_id,w.approval_id);
      -- The owner command and material changes take these locks before the request.
      owner_live:=platform.messaging_lock_owner(p.workspace_id,p.assignee_user_account_id);
      PERFORM 1 FROM app.businesses WHERE (workspace_id,id)=(p.workspace_id,p.business_id) FOR SHARE;
      PERFORM pg_advisory_xact_lock(hashtextextended(p.workspace_id::text||':'||p.business_id::text||'|CONFIGURATION_V1',2018));
      PERFORM 1 FROM app.channel_connections
        WHERE (workspace_id,business_id,id)=(p.workspace_id,p.business_id,j.connection_id) FOR SHARE;
      PERFORM 1 FROM app.conversations
        WHERE (workspace_id,business_id,id,client_id,connection_id)
          =(p.workspace_id,p.business_id,p.conversation_id,p.client_id,j.connection_id) FOR NO KEY UPDATE;
      IF NOT FOUND THEN RAISE EXCEPTION 'INVALID_INPUT' USING ERRCODE='P2001'; END IF;
      SELECT * INTO STRICT d FROM app.service_requests
        WHERE (workspace_id,id,business_id,conversation_id,client_id)
          =(p.workspace_id,p.request_id,p.business_id,p.conversation_id,p.client_id) FOR SHARE;
      SELECT * INTO STRICT p FROM app.approval_requests WHERE (workspace_id,id)=(w.workspace_id,w.approval_id) FOR UPDATE;
      PERFORM 1 FROM platform.owner_decision_wait_policies WHERE enabled
        AND (workspace_id,business_id,revision)=(p.workspace_id,p.business_id,w.policy_revision) FOR SHARE;
      policy_live:=FOUND;
      PERFORM platform.messaging_guard(p_job,p_claim);
      moment:=platform.owner_decision_wait_now();
      IF moment<w.due_at THEN RAISE EXCEPTION 'not yet due' USING ERRCODE='P2001'; END IF;
      IF current_database() IN ('asm_test','asm_local') AND owner_live AND policy_live
        AND platform.approval_validity(p,d,moment)='CURRENT'
        AND NOT EXISTS(SELECT 1 FROM app.owner_decisions r
          WHERE (r.workspace_id,r.approval_id)=(p.workspace_id,p.id))
        AND platform.owner_decision_wait_escalation(p,d,moment) IS NULL
      THEN
        UPDATE platform.owner_decision_waits SET reminded_at=moment
        WHERE (workspace_id,approval_id)=(p.workspace_id,p.id) AND reminded_at IS NULL;
        recorded:=FOUND;
      END IF;
      UPDATE platform.messaging_jobs SET status='SUCCEEDED',error_code=NULL,claim_token=NULL,lease_until=NULL,
        worker_id=NULL,completed_at=clock_timestamp(),version=version+1 WHERE id=j.id;
      RETURN recorded;
    END $$""",
}

TRIGGERS = {
    "app.approval_requests": """CREATE TRIGGER owner_decision_wait_queue AFTER INSERT ON app.approval_requests
      FOR EACH ROW EXECUTE FUNCTION platform.owner_decision_wait_queue()""",
    "app.escalations": """CREATE TRIGGER owner_decision_wait_wake AFTER UPDATE OF status ON app.escalations
      FOR EACH ROW WHEN (OLD.status='PENDING' AND NEW.status<>'PENDING')
      EXECUTE FUNCTION platform.owner_decision_wait_wake()""",
}


def escalation_timer_sql(escalation):
    return f"""CREATE FUNCTION platform.escalation_timer_execute(p_job uuid,p_claim uuid) RETURNS jsonb
      LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      DECLARE j platform.messaging_jobs%ROWTYPE; {escalation.TIMER_DECLARATIONS}
      BEGIN
        j:=platform.messaging_guard(p_job,p_claim);
        IF j.kind<>'ESCALATION_TIMER' THEN RAISE EXCEPTION 'INVALID_INPUT' USING ERRCODE='P2001'; END IF;
        PERFORM platform.turn_preflight(j,false,false);
        PERFORM platform.messaging_guard(p_job,p_claim);
        {escalation._timer_work(execute=True)}
        IF timer_outcome IS NULL AND timer_error IS NULL THEN RAISE EXCEPTION 'INVALID_INPUT' USING ERRCODE='P2001'; END IF;
        RETURN jsonb_build_object('job_id',j.id,'escalation_id',timer_e.id,'step',j.step,
          'status',CASE WHEN timer_error IS NULL THEN 'SUCCEEDED' ELSE 'DEAD' END,'error_code',timer_error,
          'outcome',timer_outcome,'recorded_at',timer_recorded);
      END $$"""


def dependencies():
    from pathlib import Path

    from alembic.script import ScriptDirectory

    scripts = op.get_context().script or ScriptDirectory(str(Path(__file__).resolve().parents[1]))
    prior = scripts.get_revision(down_revision).module
    policy, reminder, profile, callers, kernel, replace, checkout, delivery, paid = (
        prior.dependencies()
    )
    changed = prior.changed_functions(policy, reminder, kernel, replace)
    profile, callers = prior.schema_sql(policy, profile, callers, changed)
    intake = scripts.get_revision("0024").module.REPLACEMENTS
    scheduling = scripts.get_revision("0037").module
    conversation = scheduling.conversation_functions(
        scripts.get_revision("0031").module, scripts.get_revision("0021").module
    )
    previous = {
        PREFLIGHT: changed[PREFLIGHT],
        TIMER: escalation_timer_sql(scripts.get_revision("0011").module),
        VIEW: scripts.get_revision("0028").module.FUNCTIONS[VIEW],
        DECORATE: conversation[DECORATE.removesuffix("(jsonb)")],
        LIST: scripts.get_revision("0023").module.REPLACEMENTS[LIST],
        COMMAND: intake[COMMAND],
    }
    for signature in (TIMER, DECORATE, LIST, COMMAND):
        actual = hashlib.sha256(previous[signature].split("$$")[1].encode()).hexdigest()
        assert f"('{signature}','{actual}'" in profile, signature
    return prior, reminder, profile, callers, previous, checkout, delivery, paid


def changed_functions(previous, replace):
    timer = replace(
        previous[TIMER],
        "DECLARE j platform.messaging_jobs%ROWTYPE;",
        "DECLARE j platform.messaging_jobs%ROWTYPE; waiting_approval uuid;",
    )
    return {
        PREFLIGHT: replace(
            previous[PREFLIGHT],
            "IF j.kind='APPLY_PAID_HOLD'",
            f"IF j.kind IN ('APPLY_PAID_HOLD','{KIND}')",
        ),
        TIMER: replace(
            timer,
            """ELSIF j.step IN ('REMIND_1','REMIND_2') THEN
            timer_outcome:='REMINDED';
            IF j.step='REMIND_1' THEN
              UPDATE app.escalations SET first_reminded_at=coalesce(first_reminded_at,timer_moment)
                WHERE workspace_id=j.workspace_id AND id=timer_e.id RETURNING first_reminded_at INTO timer_recorded;
            ELSE
              UPDATE app.escalations SET second_reminded_at=coalesce(second_reminded_at,timer_moment)
                WHERE workspace_id=j.workspace_id AND id=timer_e.id RETURNING second_reminded_at INTO timer_recorded;
            END IF;""",
            """ELSIF j.step IN ('REMIND_1','REMIND_2') THEN
            -- Preflight holds the conversation lock shared with M6 owner commands.
            waiting_approval:=platform.owner_decision_wait_m3_approval(j.workspace_id,timer_e.id,timer_moment);
            IF waiting_approval IS NULL AND platform.owner_decision_wait_m3_linked(j.workspace_id,timer_e.id) THEN
              timer_outcome:='NOOP_TERMINAL'; timer_recorded:=timer_moment;
            ELSE
              timer_outcome:='REMINDED';
              IF j.step='REMIND_1' THEN
                UPDATE app.escalations SET first_reminded_at=coalesce(first_reminded_at,timer_moment)
                  WHERE workspace_id=j.workspace_id AND id=timer_e.id RETURNING first_reminded_at INTO timer_recorded;
              ELSE
                UPDATE app.escalations SET second_reminded_at=coalesce(second_reminded_at,timer_moment)
                  WHERE workspace_id=j.workspace_id AND id=timer_e.id RETURNING second_reminded_at INTO timer_recorded;
              END IF;
              IF waiting_approval IS NOT NULL THEN
                UPDATE platform.owner_decision_waits SET
                  m3_first_reminded_at=CASE WHEN j.step='REMIND_1' AND timer_e.first_reminded_at IS NULL
                    THEN timer_recorded ELSE m3_first_reminded_at END,
                  m3_second_reminded_at=CASE WHEN j.step='REMIND_2' AND timer_e.second_reminded_at IS NULL
                    THEN timer_recorded ELSE m3_second_reminded_at END
                WHERE (workspace_id,approval_id,escalation_id)=(j.workspace_id,waiting_approval,timer_e.id);
              END IF;
            END IF;""",
        ).replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1),
        VIEW: replace(
            previous[VIEW],
            "'status',status,'decision',decision,",
            "'status',status,'decision',decision,'wait_reminders',platform.owner_decision_wait_marks(p),",
        ).replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1),
        DECORATE: replace(
            previous[DECORATE],
            " IF NOT FOUND THEN RETURN p; END IF;",
            """ IF NOT FOUND THEN RETURN p; END IF;
 IF p->>'status'='PENDING' AND platform.owner_decision_wait_m3_linked(link.workspace_id,link.escalation_id) THEN
  p:=p||jsonb_build_object('validity','APPROVAL_LINKED','waiting',NULL,'context_hold',NULL,'can_resolve',false,'can_cancel',false);
 END IF;""",
        ).replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1),
        LIST: replace(
            previous[LIST],
            "AND (p_status='ALL' OR e.status=p_status) AND (p_at IS NULL",
            """AND (p_status='ALL' OR e.status=p_status)
            AND (p_status<>'PENDING' OR NOT platform.owner_decision_wait_m3_linked(e.workspace_id,e.id))
            AND (p_at IS NULL""",
        ),
        COMMAND: replace(
            previous[COMMAND],
            "IF p_operation='RESOLVE' AND (e.assignee_user_account_id<>actor OR validity<>'CURRENT')",
            """IF platform.owner_decision_wait_m3_linked(ws,e.id) THEN
          RAISE EXCEPTION 'STALE_STATE' USING ERRCODE='P2501'; END IF;
        IF p_operation='RESOLVE' AND (e.assignee_user_account_id<>actor OR validity<>'CURRENT')""",
        ),
    }


def job_constraints(prior, reminder, checkout, delivery, paid, forward):
    table = "platform.messaging_jobs"
    names = ("messaging_jobs_kind_check", "messaging_jobs_check")
    kinds = f"'{reminder.KIND}','{prior.KIND}'"
    for name in names:
        constraint = delivery.KERNEL_CHECKS_0028[table, name].replace(
            "'SEND_AI_PHOTO'",
            f"'SEND_AI_PHOTO','SEND_QUOTE_TEXT','{checkout.KIND}','{paid.SEND_KIND}'",
        )
        if name == "messaging_jobs_kind_check":
            constraint = constraint.replace(
                "'ESCALATION_TIMER'", f"'ESCALATION_TIMER','{paid.APPLY_KIND}'"
            )
            worker_kinds = f"{kinds},'{KIND}'" if forward else kinds
            constraint = constraint.replace(
                f"'{paid.SEND_KIND}'", f"'{paid.SEND_KIND}',{worker_kinds}"
            )
        else:
            local_kinds = f"'{paid.APPLY_KIND}','{KIND}'" if forward else f"'{paid.APPLY_KIND}'"
            applied = f"kind IN ({local_kinds})" if forward else f"kind={local_kinds}"
            constraint = constraint.replace(
                "OR (kind='ESCALATION_TIMER'",
                f"OR ({applied} AND inbox_id IS NULL AND outbox_id IS NULL AND file_id IS NULL "
                "AND turn_id IS NULL AND escalation_id IS NULL AND id=correlation_id) OR (kind='ESCALATION_TIMER'",
            )
            constraint = checkout.replace(
                constraint,
                "(kind='FETCH_IMAGE'",
                f"(kind IN ({kinds}) AND inbox_id IS NULL AND file_id IS NULL AND turn_id IS NULL "
                "AND id=correlation_id) OR (kind='FETCH_IMAGE'",
            )
        op.execute(
            f"ALTER TABLE {table} DROP CONSTRAINT {name}, ADD CONSTRAINT {name} {constraint}"
        )


def schema_sql(prior, profile, callers, changed):
    new_callers = {
        name: sql.replace(prior.PROFILE, PROFILE).replace("'0047'", "'0048'")
        for name, sql in callers.items()
    }
    additions = []
    for signature, sql in (FUNCTIONS | changed | {prior.PROFILE: profile} | new_callers).items():
        header, body, _ = sql.split("$$")
        old = re.search(r"\('" + re.escape(signature) + r"',[a-f0-9'\w,]+\),", profile)
        execute = signature in RUNTIME or (old is not None and old.group().endswith(",true),"))
        if old is not None:
            profile = profile[: old.start()] + profile[old.end() :]
        volatility = "s" if " STABLE " in header else "v"
        additions.append(
            f"('{signature}','{hashlib.sha256(body.encode()).hexdigest()}',"
            f"'{('plpgsql' if 'LANGUAGE plpgsql' in header else 'sql')}',"
            f"{str('SECURITY DEFINER' in header).lower()},'{volatility}',{str(execute).lower()})"
        )
    columns = {
        POLICIES: "workspace_id,business_id,revision,enabled,delay_minutes",
        WAITS: "workspace_id,approval_id,escalation_id,policy_revision,due_at,job_id,reminded_at,"
        "m3_first_reminded_at,m3_second_reminded_at",
    }
    rows = "".join(
        f"('{table}',ARRAY[{','.join(map(repr, names.split(',')))}]::text[]),\n"
        for table, names in columns.items()
    )
    count = len(FUNCTIONS) + 1
    return (
        profile.replace(prior.PROFILE, PROFILE, 1)
        .replace(" AS (VALUES ", " AS (VALUES " + ",\n".join(additions) + ",\n", 1)
        .replace(
            "columns_expected(table_name,column_names) AS (VALUES ",
            "columns_expected(table_name,column_names) AS (VALUES " + rows,
            1,
        )
        .replace("FROM functions)=535", f"FROM functions)={535 + count}")
        .replace("FROM expected)=534", f"FROM expected)={534 + count}")
        .replace("FROM tables)=118", "FROM tables)=120")
        .replace("FROM columns_expected)=118", "FROM columns_expected)=120")
        .replace(
            "FROM tables WHERE name IN (", f"FROM tables WHERE name IN ('{POLICIES}','{WAITS}',", 1
        )
        .replace("'0047'", "'0048'")
        .replace(prior.NONFUNCTION, NONFUNCTION),
        new_callers,
    )


def upgrade():
    prior, reminder, profile, callers, previous, checkout, delivery, paid = dependencies()
    changed = changed_functions(previous, checkout.replace)
    for name, ddl in TABLES.items():
        op.execute(ddl)
        op.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {name} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY owner_decision_wait_migrator ON {name} TO asm_migrator USING(true) WITH CHECK(true)"
        )
        op.execute(f"REVOKE ALL ON {name} FROM PUBLIC,asm_runtime")
    op.execute(INDEX)
    for signature, sql in FUNCTIONS.items():
        op.execute(sql)
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC,asm_runtime")
        if signature in RUNTIME:
            op.execute(f"GRANT EXECUTE ON FUNCTION {signature} TO asm_runtime")

    for sql in changed.values():
        op.execute(sql)
    job_constraints(prior, reminder, checkout, delivery, paid, True)
    for sql in TRIGGERS.values():
        op.execute(sql)
    # Transfer old links and history. These approvals predate the reminder policy.
    op.execute(BACKFILL)
    new_profile, new_callers = schema_sql(prior, profile, callers, changed)
    for sql in new_callers.values():
        op.execute(sql)
    op.execute(new_profile)
    op.execute(f"REVOKE ALL ON FUNCTION {PROFILE} FROM PUBLIC,asm_runtime")


def downgrade():
    prior, reminder, _, callers, previous, checkout, delivery, paid = dependencies()
    op.execute(
        f"LOCK TABLE app.approval_requests,app.escalations,platform.messaging_jobs,{POLICIES},{WAITS} IN ACCESS EXCLUSIVE MODE"
    )
    op.execute(f"""DO $$ BEGIN
      IF EXISTS(SELECT 1 FROM {POLICIES}) OR EXISTS(SELECT 1 FROM {WAITS})
        OR EXISTS(SELECT 1 FROM platform.messaging_jobs WHERE kind='{KIND}')
      THEN RAISE EXCEPTION 'OWNER_DECISION_WAIT_DURABLE_DATA' USING ERRCODE='55000'; END IF;
    END $$""")
    for sql in callers.values():
        op.execute(sql)
    op.execute(f"DROP FUNCTION {PROFILE}")
    for table, sql in reversed(TRIGGERS.items()):
        op.execute(f"DROP TRIGGER {sql.split()[2]} ON {table}")
    for sql in previous.values():
        if sql.startswith("CREATE FUNCTION"):
            sql = sql.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)
        op.execute(sql)
    job_constraints(prior, reminder, checkout, delivery, paid, False)
    for signature in reversed(FUNCTIONS):
        op.execute(f"DROP FUNCTION {signature}")
    for name in reversed(TABLES):
        op.execute(f"DROP TABLE {name}")
