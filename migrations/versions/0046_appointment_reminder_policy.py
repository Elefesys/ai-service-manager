"""Apply local quiet hours and recipient frequency at reminder send admission."""

import hashlib
import re

from alembic import op

revision = "0046"
down_revision = "0045"
branch_labels = None
depends_on = None

PROFILE = "platform.appointment_reminder_policy_schema_profile()"
NONFUNCTION = "2680a8657d9fbe937a1134ecf2a2ebfc11b08ae3f9823be6161520b0b5e23090"
QUIET = "platform.appointment_reminder_quiet(text,integer,integer,timestamptz)"
RELEASE = "platform.appointment_reminder_release(platform.messaging_jobs,timestamptz)"
REJECT = "platform.appointment_reminder_reject(platform.messaging_jobs,platform.appointment_reminders,text,timestamptz)"
RECOVER = "platform.messaging_recover_expired(timestamptz,timestamptz,uuid)"

COLUMN_DELTA = {
    "platform.appointment_reminder_policies": (
        "policy_timezone",
        "quiet_start_minute",
        "quiet_end_minute",
        "min_interval_minutes",
    ),
    "platform.appointment_reminders": ("deferred_until", "dispatch_started_at"),
}
SKIP_REASONS = (
    "'CANCELLED','EXPIRED','POLICY_CHANGED','RECIPIENT_MISMATCH',"
    "'HUMAN_REVIEW','CONTROL_CHANGED','ROUTE_UNAVAILABLE'"
)

HELPERS = {
    QUIET: r"""CREATE FUNCTION platform.appointment_reminder_quiet(
      p_zone text,p_start integer,p_end integer,p_moment timestamptz
    ) RETURNS boolean LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
      SELECT (extract(hour FROM local_at)::integer*60+extract(minute FROM local_at)::integer-p_start+1440)%1440
        < (p_end-p_start+1440)%1440
      FROM (SELECT p_moment AT TIME ZONE p_zone AS local_at) local_clock
    $$""",
    RELEASE: r"""CREATE FUNCTION platform.appointment_reminder_release(
      j platform.messaging_jobs,p_available_at timestamptz
    ) RETURNS void LANGUAGE sql VOLATILE SET search_path=pg_catalog,pg_temp AS $$
      UPDATE platform.messaging_jobs SET status='READY',available_at=p_available_at,
        claim_token=NULL,lease_until=NULL,worker_id=NULL,error_code=NULL,
        telegram_probe_claim=NULL,telegram_probe_generation=NULL,telegram_probe_version=NULL,
        attempt_count=0,first_started_at=NULL,version=version+1
      WHERE (id,workspace_id,kind,status,claim_token)
        =(j.id,j.workspace_id,'SEND_APPOINTMENT_REMINDER','RUNNING',j.claim_token)
    $$""",
    REJECT: r"""CREATE FUNCTION platform.appointment_reminder_reject(
      j platform.messaging_jobs,r platform.appointment_reminders,p_reason text,p_moment timestamptz
    ) RETURNS jsonb LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
    DECLARE next_allowed timestamptz;
    BEGIN
      IF p_reason='QUIET_HOURS' AND r.deferred_until IS NULL THEN
        -- Search real instants. A missing or repeated wall-clock hour cannot
        -- invent a send time, or queue the same goal twice.
        SELECT greatest(candidate,p_moment) INTO next_allowed
        FROM platform.appointment_reminder_policies p
        CROSS JOIN LATERAL generate_series(date_trunc('minute',p_moment),
          r.expires_at,interval '1 minute') AS minutes(candidate)
        WHERE (p.workspace_id,p.business_id)=(r.workspace_id,r.business_id) AND p_moment<r.expires_at
          AND candidate<r.expires_at AND NOT platform.appointment_reminder_quiet(
            p.policy_timezone,p.quiet_start_minute,p.quiet_end_minute,greatest(candidate,p_moment))
        ORDER BY candidate LIMIT 1;
        IF next_allowed IS NOT NULL THEN
          UPDATE platform.appointment_reminders SET deferred_until=next_allowed
            WHERE (workspace_id,id)=(r.workspace_id,r.id);
          PERFORM platform.appointment_reminder_release(j,next_allowed);
          RETURN jsonb_build_object('code','UNAVAILABLE','status','PENDING');
        END IF;
      END IF;
      UPDATE platform.appointment_reminders SET skip_reason=p_reason
        WHERE (workspace_id,id)=(r.workspace_id,r.id);
      PERFORM platform.messaging_reschedule(j.id,'NOT_ALLOWED',false);
      RETURN jsonb_build_object('code','NOT_ALLOWED','status','FAILED');
    END $$""",
}


def changed_functions(prior, replace, recovery):
    queue = replace(
        prior.FUNCTIONS[prior.QUEUE],
        "IF NOT FOUND THEN RETURN NEW; END IF;",
        "IF NOT FOUND OR p.policy_timezone IS NULL THEN RETURN NEW; END IF;",
    )
    block = prior.FUNCTIONS[prior.BLOCK]
    block = replace(
        block, "policy_live boolean;", "p platform.appointment_reminder_policies%ROWTYPE;"
    )
    block = replace(
        block,
        "PERFORM 1 FROM platform.appointment_reminder_policies",
        "SELECT * INTO p FROM platform.appointment_reminder_policies",
    )
    block = replace(
        block,
        """      policy_live:=FOUND;
      moment:=platform.appointment_reminder_now();
      IF NOT policy_live THEN RETURN 'POLICY_CHANGED'; END IF;""",
        """      IF NOT FOUND OR p.policy_timezone IS NULL THEN RETURN 'POLICY_CHANGED'; END IF;
      moment:=platform.appointment_reminder_now();""",
    )
    block = replace(
        block,
        "      IF NOT route_live OR NOT rights_present",
        """      IF platform.appointment_reminder_quiet(
        p.policy_timezone,p.quiet_start_minute,p.quiet_end_minute,moment)
        THEN RETURN 'QUIET_HOURS'; END IF;
      IF NOT route_live OR NOT rights_present""",
    )
    probe = replace(
        prior.FUNCTIONS[prior.PROBE],
        "s platform.telegram_connection_state%ROWTYPE;",
        "s platform.telegram_connection_state%ROWTYPE; blocked text;",
    )
    probe = replace(
        probe,
        """      IF r.skip_reason IS NOT NULL OR platform.appointment_reminder_block(j,r) IS NOT NULL THEN RETURN NULL; END IF;
      PERFORM platform.messaging_guard(p_job,p_claim);""",
        """      blocked:=coalesce(r.skip_reason,platform.appointment_reminder_block(j,r));
      PERFORM platform.messaging_guard(p_job,p_claim);
      IF blocked IS NOT NULL THEN
        PERFORM platform.appointment_reminder_reject(j,r,blocked,platform.appointment_reminder_now());
        RETURN NULL;
      END IF;""",
    )
    send = replace(
        prior.FUNCTIONS[prior.SEND],
        "dispatch uuid:=gen_random_uuid(); box uuid;",
        "dispatch uuid:=gen_random_uuid(); box uuid; moment timestamptz; p platform.appointment_reminder_policies%ROWTYPE;",
    )
    send = replace(
        send,
        """            RETURN jsonb_build_object('code','UNAVAILABLE','status',
              platform.messaging_reschedule(j.id,'DEPENDENCY_UNAVAILABLE',true)->>'status');""",
        """            IF j.outbox_id IS NULL THEN
              -- The probe became stale before the first send permit. A later
              -- worker can probe again until the reminder's own deadline.
              PERFORM platform.appointment_reminder_release(j,
                least(r.expires_at,clock_timestamp()+interval '1 second'));
              RETURN jsonb_build_object('code','UNAVAILABLE','status','PENDING');
            END IF;
            RETURN jsonb_build_object('code','UNAVAILABLE','status',
              platform.messaging_reschedule(j.id,'DEPENDENCY_UNAVAILABLE',true)->>'status');""",
    )
    send = replace(
        send,
        """        IF platform.appointment_reminder_now()>=r.expires_at THEN blocked:='EXPIRED'; END IF;
      END IF;
      IF blocked IS NOT NULL THEN
        UPDATE platform.appointment_reminders SET skip_reason=blocked WHERE (workspace_id,id)=(r.workspace_id,r.id);
        PERFORM platform.messaging_reschedule(j.id,'NOT_ALLOWED',false);
        RETURN jsonb_build_object('code','NOT_ALLOWED','status','FAILED');
      END IF;""",
        """        SELECT * INTO STRICT p FROM platform.appointment_reminder_policies
          WHERE (workspace_id,business_id)=(r.workspace_id,r.business_id);
        moment:=platform.appointment_reminder_now();
        IF moment>=r.expires_at THEN blocked:='EXPIRED';
        ELSIF platform.appointment_reminder_quiet(
          p.policy_timezone,p.quiet_start_minute,p.quiet_end_minute,moment) THEN blocked:='QUIET_HOURS';
        ELSIF blocked IS NULL AND EXISTS(
          SELECT 1 FROM platform.appointment_reminders other
          WHERE (other.workspace_id,other.business_id,other.client_id)=(r.workspace_id,r.business_id,r.client_id)
            AND other.id<>r.id AND other.dispatch_started_at>moment-make_interval(mins=>p.min_interval_minutes)
        ) THEN blocked:='FREQUENCY_LIMIT'; END IF;
      END IF;
      IF blocked IS NOT NULL THEN
        RETURN platform.appointment_reminder_reject(j,r,blocked,platform.appointment_reminder_now());
      END IF;

      -- The calendar resource lock is per business. Check and charge the
      -- recipient's interval under that same lock, together with the permit.
      UPDATE platform.appointment_reminders SET dispatch_started_at=moment
        WHERE (workspace_id,id)=(r.workspace_id,r.id);""",
    )
    recover = replace(
        recovery,
        "          pos:=j.lease_until;",
        """          pos:=j.lease_until;
          IF j.kind='SEND_APPOINTMENT_REMINDER' AND j.outbox_id IS NULL THEN
            -- No permit ever committed. The goal's useful deadline governs
            -- recovery, including after a long stop of all workers.
            PERFORM platform.appointment_reminder_release(j,greatest(j.available_at,clock_timestamp()));
            RETURN jsonb_build_object('step','RECOVERED','scan_until',cutoff,'at',pos,'id',j.id);
          END IF;""",
    )
    return {
        signature: definition.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)
        for signature, definition in {
            prior.QUEUE: queue,
            prior.BLOCK: block,
            prior.PROBE: probe,
            prior.SEND: send,
            RECOVER: recover,
        }.items()
    }


def dependencies():
    from pathlib import Path

    from alembic.script import ScriptDirectory

    scripts = op.get_context().script or ScriptDirectory(str(Path(__file__).resolve().parents[1]))
    prior = scripts.get_revision(down_revision).module
    old, profile, callers, checkout, delivery, paid, kernel = prior.dependencies()
    _, updated = prior.kernel_sql(checkout, delivery, paid, kernel)
    profile, callers = prior.schema_sql(old, profile, callers, updated)
    return prior, profile, callers, checkout.replace, updated[RECOVER]


def schema_sql(prior, profile, callers, changed):
    new_callers = {
        name: sql.replace(prior.PROFILE, PROFILE).replace("'0045'", "'0046'")
        for name, sql in callers.items()
    }
    additions = []
    for signature, sql in (HELPERS | changed | {prior.PROFILE: profile} | new_callers).items():
        header, body, _ = sql.split("$$")
        old = re.search(r"\('" + re.escape(signature) + r"',[a-f0-9'\w,]+\),", profile)
        execute = old is not None and old.group().endswith(",true),")
        if old is not None:
            profile = profile[: old.start()] + profile[old.end() :]
        additions.append(
            f"('{signature}','{hashlib.sha256(body.encode()).hexdigest()}',"
            f"'{('plpgsql' if 'LANGUAGE plpgsql' in header else 'sql')}',"
            f"{str('SECURITY DEFINER' in header).lower()},"
            f"'{('s' if ' STABLE ' in header else 'v')}',{str(execute).lower()})"
        )
    for table, columns in COLUMN_DELTA.items():
        row = re.search(r"\('" + re.escape(table) + r"',ARRAY\[[^\]]+\]::text\[\]\),", profile)
        assert row is not None
        profile = (
            profile[: row.start()]
            + row.group().replace("]::text[]", "," + ",".join(map(repr, columns)) + "]::text[]")
            + profile[row.end() :]
        )
    new_count = len(HELPERS) + 1
    profile = (
        profile.replace(prior.PROFILE, PROFILE, 1)
        .replace(" AS (VALUES ", " AS (VALUES " + ",\n".join(additions) + ",\n", 1)
        .replace("FROM functions)=518", f"FROM functions)={518 + new_count}")
        .replace("FROM expected)=517", f"FROM expected)={517 + new_count}")
        .replace("'0045'", "'0046'")
        .replace(prior.NONFUNCTION, NONFUNCTION)
    )
    return profile, new_callers


def upgrade():
    prior, profile, callers, replace, recovery = dependencies()
    changed = changed_functions(prior, replace, recovery)
    op.execute(f"""ALTER TABLE {prior.POLICIES}
      ADD COLUMN policy_timezone text,
      ADD COLUMN quiet_start_minute integer,
      ADD COLUMN quiet_end_minute integer,
      ADD COLUMN min_interval_minutes integer,
      ADD CONSTRAINT appointment_reminder_policy_settings CHECK (
        num_nonnulls(policy_timezone,quiet_start_minute,quiet_end_minute,min_interval_minutes)=0 OR
        (num_nonnulls(policy_timezone,quiet_start_minute,quiet_end_minute,min_interval_minutes)=4 AND
         (policy_timezone='UTC' OR policy_timezone ~ '^[A-Za-z_]+(/[A-Za-z0-9_+-]+)+$') AND
         timezone(policy_timezone,make_timestamptz(2000,1,1,0,0,0,'UTC')) IS NOT NULL AND
         quiet_start_minute BETWEEN 0 AND 1439 AND quiet_end_minute BETWEEN 0 AND 1439 AND
         min_interval_minutes BETWEEN 1 AND 10080))""")
    op.execute(f"""ALTER TABLE {prior.INTENTS}
      ADD COLUMN deferred_until timestamptz,
      ADD COLUMN dispatch_started_at timestamptz,
      ADD CONSTRAINT appointment_reminder_deferred_until CHECK(due_at<deferred_until AND deferred_until<expires_at),
      ADD CONSTRAINT appointment_reminder_dispatch_started_at CHECK(isfinite(dispatch_started_at)),
      DROP CONSTRAINT appointment_reminders_skip_reason_check,
      ADD CONSTRAINT appointment_reminders_skip_reason_check CHECK(skip_reason IN
        ({SKIP_REASONS},'QUIET_HOURS','FREQUENCY_LIMIT'))""")
    op.execute(f"""UPDATE {prior.INTENTS} r SET dispatch_started_at=coalesce(b.completed_at,m.occurred_at)
      FROM app.outbox_events b JOIN app.messages m ON (m.workspace_id,m.id)=(b.workspace_id,b.message_id)
      WHERE (r.workspace_id,r.message_id)=(b.workspace_id,b.message_id) AND b.kind='{prior.KIND}'
        AND b.attempt_id IS NOT NULL""")
    op.execute(f"""CREATE INDEX appointment_reminder_recipient_dispatch_idx
      ON {prior.INTENTS}(workspace_id,business_id,client_id,dispatch_started_at)
      WHERE dispatch_started_at IS NOT NULL""")
    for signature, sql in HELPERS.items():
        op.execute(sql)
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC,asm_runtime")
    for sql in changed.values():
        op.execute(sql)
    new_profile, new_callers = schema_sql(prior, profile, callers, changed)
    for sql in new_callers.values():
        op.execute(sql)
    op.execute(new_profile)
    op.execute(f"REVOKE ALL ON FUNCTION {PROFILE} FROM PUBLIC,asm_runtime")


def downgrade():
    prior, _, callers, _, recovery = dependencies()
    op.execute(f"LOCK TABLE {prior.INTENTS},{prior.POLICIES} IN ACCESS EXCLUSIVE MODE")
    op.execute(f"""DO $$ BEGIN
      IF EXISTS(SELECT 1 FROM {prior.POLICIES} WHERE policy_timezone IS NOT NULL)
        OR EXISTS(SELECT 1 FROM {prior.INTENTS} WHERE deferred_until IS NOT NULL
          OR skip_reason IN ('QUIET_HOURS','FREQUENCY_LIMIT'))
      THEN RAISE EXCEPTION 'APPOINTMENT_REMINDER_POLICY_DURABLE_DATA' USING ERRCODE='55000'; END IF;
    END $$""")
    for sql in callers.values():
        op.execute(sql)
    op.execute(f"DROP FUNCTION {PROFILE}")
    op.execute(recovery)
    for signature in (prior.SEND, prior.PROBE, prior.BLOCK, prior.QUEUE):
        op.execute(
            prior.FUNCTIONS[signature].replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)
        )
    for signature in reversed(HELPERS):
        op.execute(f"DROP FUNCTION {signature}")
    op.execute(f"""ALTER TABLE {prior.INTENTS}
      DROP COLUMN dispatch_started_at,DROP COLUMN deferred_until,
      DROP CONSTRAINT appointment_reminders_skip_reason_check,
      ADD CONSTRAINT appointment_reminders_skip_reason_check CHECK(skip_reason IN ({SKIP_REASONS}))""")
    op.execute(f"""ALTER TABLE {prior.POLICIES} DROP COLUMN policy_timezone,
      DROP COLUMN quiet_start_minute,DROP COLUMN quiet_end_minute,DROP COLUMN min_interval_minutes""")
