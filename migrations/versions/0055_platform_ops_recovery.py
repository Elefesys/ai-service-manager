"""Authorize and record narrow Platform Ops recovery commands."""

import hashlib
import re

from alembic import op

revision = "0055"
down_revision = "0054"
branch_labels = None
depends_on = None

PROFILE = "platform.ops_recovery_schema_profile()"
PREVIOUS_NONFUNCTION = "e59011c095a3d566e2617c3a455de76be588fe1b99e8a8b6c53e4334aa492ce4"
NONFUNCTION = "659e515457c760f50c65d8f00319b33e78771dab161b8afff8f78ebd5c6d7184"

PERMISSIONS = "platform.ops_recovery_permissions"
RECEIPTS = "platform.ops_recovery_receipts"
AUDIT = "platform.ops_recovery_audit"

TABLES = {
    PERMISSIONS: """CREATE TABLE platform.ops_recovery_permissions (
      user_account_id uuid NOT NULL REFERENCES platform.user_accounts(id),
      workspace_id uuid NOT NULL REFERENCES platform.workspaces(id),
      action text NOT NULL CHECK (action IN ('retry','replay','resync')),
      granted_at timestamptz NOT NULL DEFAULT clock_timestamp() CHECK (isfinite(granted_at)),
      revoked_at timestamptz CHECK (isfinite(revoked_at) AND revoked_at>=granted_at),
      PRIMARY KEY (user_account_id,workspace_id,action)
    )""",
    RECEIPTS: """CREATE TABLE platform.ops_recovery_receipts (
      id uuid PRIMARY KEY,
      actor_id uuid NOT NULL REFERENCES platform.user_accounts(id),
      workspace_id uuid NOT NULL REFERENCES platform.workspaces(id),
      action text NOT NULL CHECK (action IN ('retry','replay','resync')),
      target_id uuid NOT NULL,
      expected_state text NOT NULL CHECK (char_length(expected_state) BETWEEN 1 AND 96),
      reason text NOT NULL CHECK (reason=btrim(reason) AND char_length(reason) BETWEEN 1 AND 240),
      command_key uuid NOT NULL,
      correlation_id uuid NOT NULL UNIQUE,
      permission_granted_at timestamptz NOT NULL CHECK (isfinite(permission_granted_at)),
      submitted_at timestamptz NOT NULL CHECK (isfinite(submitted_at)),
      completed_at timestamptz CHECK (isfinite(completed_at) AND completed_at>=submitted_at),
      status text NOT NULL CHECK (status IN ('ACCEPTED','COMPLETED','DENIED','UNKNOWN','IN_PROGRESS')),
      reason_code text NOT NULL CHECK (reason_code ~ '^[A-Z][A-Z0-9_]{0,63}$'),
      result_id uuid,
      domain_metadata jsonb NOT NULL CHECK (jsonb_typeof(domain_metadata)='object'),
      lease_token uuid,
      lease_until timestamptz CHECK (isfinite(lease_until)),
      UNIQUE (actor_id,command_key),
      CHECK ((status='IN_PROGRESS')=(lease_token IS NOT NULL)),
      CHECK ((lease_token IS NULL)=(lease_until IS NULL)),
      CHECK ((status='IN_PROGRESS')=(completed_at IS NULL)),
      CHECK (status<>'IN_PROGRESS' OR action='resync')
    )""",
    AUDIT: """CREATE TABLE platform.ops_recovery_audit (
      id uuid PRIMARY KEY DEFAULT uuidv7(),
      occurred_at timestamptz NOT NULL DEFAULT clock_timestamp() CHECK (isfinite(occurred_at)),
      actor_id uuid NOT NULL REFERENCES platform.user_accounts(id),
      actor_kind text NOT NULL DEFAULT 'PLATFORM_OPERATOR' CHECK (actor_kind='PLATFORM_OPERATOR'),
      workspace_id uuid NOT NULL,
      action text NOT NULL CHECK (action IN ('retry','replay','resync')),
      target_id uuid NOT NULL,
      expected_state text NOT NULL CHECK (char_length(expected_state) BETWEEN 1 AND 96),
      reason text NOT NULL CHECK (reason=btrim(reason) AND char_length(reason) BETWEEN 1 AND 240),
      command_key uuid NOT NULL,
      receipt_id uuid REFERENCES platform.ops_recovery_receipts(id),
      correlation_id uuid NOT NULL,
      outcome text NOT NULL CHECK (outcome IN ('ACCEPTED','COMPLETED','DENIED','UNKNOWN','IN_PROGRESS')),
      reason_code text NOT NULL CHECK (reason_code ~ '^[A-Z][A-Z0-9_]{0,63}$')
    )""",
}

TABLE_COLUMNS = {
    PERMISSIONS: (
        "user_account_id",
        "workspace_id",
        "action",
        "granted_at",
        "revoked_at",
    ),
    RECEIPTS: (
        "id",
        "actor_id",
        "workspace_id",
        "action",
        "target_id",
        "expected_state",
        "reason",
        "command_key",
        "correlation_id",
        "permission_granted_at",
        "submitted_at",
        "completed_at",
        "status",
        "reason_code",
        "result_id",
        "domain_metadata",
        "lease_token",
        "lease_until",
    ),
    AUDIT: (
        "id",
        "occurred_at",
        "actor_id",
        "actor_kind",
        "workspace_id",
        "action",
        "target_id",
        "expected_state",
        "reason",
        "command_key",
        "receipt_id",
        "correlation_id",
        "outcome",
        "reason_code",
    ),
}

CAPTURE_DISPATCH = "platform.ops_capture_dispatch_started_at()"
CHECK_EXPIRY = "platform.ops_recovery_check_expiry(timestamptz)"
REQUIRE_SESSION = "platform.ops_require_session(text)"
AUTHORITY = "platform.ops_recovery_authority(text,uuid,text)"
VIEW = "platform.ops_recovery_view(platform.ops_recovery_receipts)"
WRITE_AUDIT = "platform.ops_recovery_record(platform.ops_recovery_receipts)"
SAVE_RESULT = "platform.ops_recovery_save(platform.ops_recovery_receipts,jsonb)"
COMMAND = "platform.ops_recovery_command(text,uuid,text,uuid,text,text,uuid,jsonb)"
FINISH = "platform.ops_recovery_finish(text,uuid,uuid,uuid,jsonb)"

C2_DEFINITIONS = {
    CAPTURE_DISPATCH: """CREATE FUNCTION platform.ops_capture_dispatch_started_at()
      RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      BEGIN
        NEW.dispatch_started_at := clock_timestamp();
        RETURN NEW;
      END $$""",
    CHECK_EXPIRY: """CREATE FUNCTION platform.ops_recovery_check_expiry(p_expires_at timestamptz)
      RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      BEGIN
        IF p_expires_at IS NULL OR p_expires_at<=clock_timestamp() THEN
          RAISE EXCEPTION 'SESSION_REQUIRED' USING ERRCODE='P3201';
        END IF;
      END $$""",
    AUTHORITY: """CREATE FUNCTION platform.ops_recovery_authority(
      p_hash text,p_workspace uuid,p_action text
    ) RETURNS TABLE(actor_id uuid,permission_granted_at timestamptz,session_expires_at timestamptz)
      LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      DECLARE locked platform.auth_sessions%ROWTYPE; assignment timestamptz;
      BEGIN
        locked := platform.auth_lock_session(p_hash,false);
        IF locked.user_account_id IS NULL THEN
          RAISE EXCEPTION 'SESSION_REQUIRED' USING ERRCODE='P3201';
        END IF;
        IF locked.purpose<>'PLATFORM_OPS' THEN
          RAISE EXCEPTION 'ACCESS_DENIED' USING ERRCODE='P3201';
        END IF;
        SELECT g.granted_at INTO assignment
        FROM platform.ops_recovery_permissions g
        JOIN platform.platform_role_assignments role ON role.user_account_id=g.user_account_id
        JOIN platform.workspaces w ON w.id=g.workspace_id
        WHERE (g.user_account_id,g.workspace_id,g.action)=(locked.user_account_id,p_workspace,p_action)
          AND g.revoked_at IS NULL AND g.granted_at<=clock_timestamp()
          AND role.role='PLATFORM_OPERATOR' AND role.revoked_at IS NULL
          AND role.granted_at<=locked.created_at AND w.status='ACTIVE'
        FOR SHARE OF g,role,w;
        PERFORM platform.ops_recovery_check_expiry(locked.expires_at);
        RETURN QUERY SELECT locked.user_account_id,assignment,locked.expires_at;
      END $$""",
    VIEW: """CREATE FUNCTION platform.ops_recovery_view(r platform.ops_recovery_receipts)
      RETURNS jsonb LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      SELECT jsonb_build_object(
        'id',r.id,'action',r.action,'target_id',r.target_id,'status',r.status,
        'reason_code',r.reason_code,'correlation_id',r.correlation_id,'submitted_at',r.submitted_at,
        'result_id',r.result_id,'job_id',r.domain_metadata->'job_id',
        'outbox_id',r.domain_metadata->'outbox_id','inbox_id',r.domain_metadata->'inbox_id',
        'message_id',r.domain_metadata->'message_id',
        'domain_correlation_id',r.domain_metadata->'domain_correlation_id',
        'domain_ids',r.domain_metadata->'domain_ids','event_result',r.domain_metadata->'event_result'
      )
      $$""",
    WRITE_AUDIT: """CREATE FUNCTION platform.ops_recovery_record(r platform.ops_recovery_receipts)
      RETURNS void LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      INSERT INTO platform.ops_recovery_audit(
        actor_id,workspace_id,action,target_id,expected_state,reason,command_key,
        receipt_id,correlation_id,outcome,reason_code
      ) VALUES (
        r.actor_id,r.workspace_id,r.action,r.target_id,r.expected_state,r.reason,r.command_key,
        r.id,r.correlation_id,r.status,r.reason_code
      )
      $$""",
    SAVE_RESULT: """CREATE FUNCTION platform.ops_recovery_save(
      r platform.ops_recovery_receipts, result jsonb
    ) RETURNS platform.ops_recovery_receipts
      LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      BEGIN
        r.status := result->>'status';
        r.reason_code := result->>'reason_code';
        r.result_id := (result->>'result_id')::uuid;
        r.domain_metadata := jsonb_strip_nulls(jsonb_build_object(
          'job_id',(result->>'job_id')::uuid,'outbox_id',(result->>'outbox_id')::uuid,
          'inbox_id',(result->>'inbox_id')::uuid,'message_id',(result->>'message_id')::uuid,
          'domain_correlation_id',(result->>'domain_correlation_id')::uuid,
          'event_result',result->>'event_result','domain_ids',result->'domain_ids'
        ));
        IF r.status='IN_PROGRESS' THEN
          r.lease_token := (result#>>'{claim,lease_token}')::uuid;
          r.lease_until := (result->>'lease_until')::timestamptz;
        ELSE
          r.lease_token := NULL;
          r.lease_until := NULL;
          r.completed_at := clock_timestamp();
        END IF;
        INSERT INTO platform.ops_recovery_receipts AS saved
          SELECT (r).*
        ON CONFLICT (id) DO UPDATE SET
          status=EXCLUDED.status,reason_code=EXCLUDED.reason_code,result_id=EXCLUDED.result_id,
          domain_metadata=EXCLUDED.domain_metadata,lease_token=EXCLUDED.lease_token,
          lease_until=EXCLUDED.lease_until,completed_at=EXCLUDED.completed_at
        WHERE saved.status='IN_PROGRESS'
        RETURNING saved.* INTO STRICT r;
        PERFORM platform.ops_recovery_record(r);
        RETURN r;
      END $$""",
    COMMAND: """CREATE FUNCTION platform.ops_recovery_command(
      p_hash text,p_workspace uuid,p_action text,p_target uuid,p_expected text,p_reason text,
      p_key uuid,p_shops jsonb
    ) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      DECLARE actor uuid; assignment timestamptz; expires_at timestamptz;
        r platform.ops_recovery_receipts%ROWTYPE; result jsonb;
      BEGIN
        IF p_workspace IS NULL OR p_action IS NULL OR p_action NOT IN ('retry','replay','resync')
          OR p_target IS NULL OR p_expected IS NULL OR char_length(p_expected) NOT BETWEEN 1 AND 96
          OR p_reason IS NULL OR p_reason<>btrim(p_reason) OR char_length(p_reason) NOT BETWEEN 1 AND 240
          OR p_key IS NULL OR jsonb_typeof(p_shops) IS DISTINCT FROM 'array'
        THEN RAISE EXCEPTION 'INVALID_REQUEST' USING ERRCODE='P3201'; END IF;
        SELECT * INTO actor,assignment,expires_at
          FROM platform.ops_recovery_authority(p_hash,p_workspace,p_action);
        IF assignment IS NULL THEN
          r.actor_id := actor;
          r.workspace_id := p_workspace;
          r.action := p_action;
          r.target_id := p_target;
          r.expected_state := p_expected;
          r.reason := p_reason;
          r.command_key := p_key;
          r.correlation_id := uuidv7();
          r.submitted_at := clock_timestamp();
          r.status := 'DENIED';
          r.reason_code := 'ACCESS_DENIED';
          PERFORM platform.ops_recovery_record(r);
          PERFORM platform.ops_recovery_check_expiry(expires_at);
          RETURN platform.ops_recovery_view(r);
        END IF;

        PERFORM pg_advisory_xact_lock(hashtextextended('ops_recovery:'||actor::text||':'||p_key::text,0));
        SELECT * INTO r FROM platform.ops_recovery_receipts
          WHERE actor_id=actor AND command_key=p_key FOR UPDATE;
        PERFORM platform.ops_recovery_check_expiry(expires_at);
        IF r.id IS NOT NULL THEN
          IF (r.workspace_id,r.action,r.target_id,r.expected_state,r.reason)
            IS DISTINCT FROM (p_workspace,p_action,p_target,p_expected,p_reason) THEN
            RAISE EXCEPTION 'COMMAND_CONFLICT' USING ERRCODE='P3201';
          END IF;
          IF r.status<>'IN_PROGRESS' THEN RETURN platform.ops_recovery_view(r); END IF;
          IF r.permission_granted_at IS DISTINCT FROM assignment THEN
            r := platform.ops_recovery_save(r,'{"status":"DENIED","reason_code":"ACCESS_DENIED"}');
            PERFORM platform.ops_recovery_check_expiry(expires_at);
            r.id := NULL;
            RETURN platform.ops_recovery_view(r);
          END IF;
          IF r.lease_until>clock_timestamp() THEN RETURN platform.ops_recovery_view(r); END IF;
        ELSE
          r.id := uuidv7();
          r.actor_id := actor;
          r.workspace_id := p_workspace;
          r.action := p_action;
          r.target_id := p_target;
          r.expected_state := p_expected;
          r.reason := p_reason;
          r.command_key := p_key;
          r.correlation_id := uuidv7();
          r.permission_granted_at := assignment;
          r.submitted_at := clock_timestamp();
        END IF;
        IF p_action='retry' THEN
          result := platform.ops_retry_job(p_workspace,p_target,p_expected,expires_at);
        ELSIF p_action='replay' THEN
          result := platform.ops_replay_event(p_workspace,p_target,p_expected,expires_at);
        ELSE
          result := platform.ops_resync_payment_claim(
            p_workspace,p_target,p_expected,p_shops,r.lease_token,expires_at);
        END IF;
        r := platform.ops_recovery_save(r,result);
        -- Any waits during domain persistence or audit also belong to this transaction.
        PERFORM platform.ops_recovery_check_expiry(expires_at);
        IF r.status='IN_PROGRESS' THEN
          RETURN platform.ops_recovery_view(r)||jsonb_build_object('claim',result->'claim');
        END IF;
        RETURN platform.ops_recovery_view(r);
      END $$""",
    FINISH: """CREATE FUNCTION platform.ops_recovery_finish(
      p_hash text,p_workspace uuid,p_receipt uuid,p_lease uuid,p_observation jsonb
    ) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      DECLARE actor uuid; assignment timestamptz; expires_at timestamptz;
        r platform.ops_recovery_receipts%ROWTYPE; result jsonb;
      BEGIN
        IF p_workspace IS NULL OR p_receipt IS NULL OR p_lease IS NULL
          OR (p_observation IS NOT NULL AND jsonb_typeof(p_observation)<>'object') THEN
          RAISE EXCEPTION 'INVALID_REQUEST' USING ERRCODE='P3201';
        END IF;
        SELECT * INTO actor,assignment,expires_at
          FROM platform.ops_recovery_authority(p_hash,p_workspace,'resync');
        SELECT * INTO r FROM platform.ops_recovery_receipts
          WHERE (id,workspace_id,actor_id,action)=(p_receipt,p_workspace,actor,'resync') FOR UPDATE;
        PERFORM platform.ops_recovery_check_expiry(expires_at);
        IF r.id IS NULL THEN
          RAISE EXCEPTION 'NOT_FOUND' USING ERRCODE='P3201';
        END IF;
        IF assignment IS NULL OR r.permission_granted_at IS DISTINCT FROM assignment THEN
          IF r.status='IN_PROGRESS' AND r.lease_token=p_lease THEN
            r := platform.ops_recovery_save(r,'{"status":"DENIED","reason_code":"ACCESS_DENIED"}');
            PERFORM platform.ops_recovery_check_expiry(expires_at);
            r.id := NULL;
            RETURN platform.ops_recovery_view(r);
          END IF;
          RAISE EXCEPTION 'ACCESS_DENIED' USING ERRCODE='P3201';
        END IF;
        IF r.status<>'IN_PROGRESS' OR r.lease_token IS DISTINCT FROM p_lease THEN
          RETURN platform.ops_recovery_view(r);
        END IF;
        result := platform.ops_resync_payment_finish(
          p_workspace,r.target_id,p_lease,p_observation,expires_at);
        r := platform.ops_recovery_save(r,result);
        PERFORM platform.ops_recovery_check_expiry(expires_at);
        RETURN platform.ops_recovery_view(r);
      END $$""",
}

C3_DEFINITIONS = {
    "platform.ops_retry_reason(platform.messaging_jobs,app.outbox_events,timestamptz)": """
      CREATE FUNCTION platform.ops_retry_reason(
        p_job platform.messaging_jobs,p_box app.outbox_events,p_as_of timestamptz
      ) RETURNS text LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      SELECT CASE
        WHEN p_job.id IS NULL THEN 'TARGET_NOT_FOUND'
        WHEN p_box.status='UNKNOWN' OR p_job.error_code='UNKNOWN_EXTERNAL_RESULT'
          OR p_job.last_outcome='UNKNOWN' THEN 'UNKNOWN_EXTERNAL_RESULT'
        WHEN p_box.attempt_id IS NOT NULL OR p_job.last_attempt_id IS NOT NULL
          THEN 'EXTERNAL_CALL_STARTED'
        WHEN p_job.kind<>'SEND_MANUAL_TEXT' OR p_box.id IS NULL
          OR (p_box.workspace_id,p_box.id,p_box.connection_id)
              IS DISTINCT FROM (p_job.workspace_id,p_job.outbox_id,p_job.connection_id)
          OR p_job.status<>'READY' OR p_box.status<>'PENDING'
          OR p_job.error_code IS NULL OR p_job.error_code NOT IN ('DEPENDENCY_TIMEOUT','DEPENDENCY_UNAVAILABLE')
          THEN 'JOB_NOT_RETRYABLE'
        WHEN p_job.attempt_count>=5 OR p_job.first_started_at IS NULL
          OR p_job.first_started_at+interval '15 minutes'<=p_as_of THEN 'RETRY_EXHAUSTED'
      END
      $$""",
    "platform.ops_replay_reason(platform.inbox_events,platform.messaging_jobs,timestamptz)": """
      CREATE FUNCTION platform.ops_replay_reason(
        p_event platform.inbox_events,p_job platform.messaging_jobs,p_as_of timestamptz
      ) RETURNS text LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      SELECT CASE
        WHEN p_event.id IS NULL THEN 'TARGET_NOT_FOUND'
        WHEN p_event.status='FAILED' THEN 'EVENT_FAILED'
        WHEN p_job.id IS NULL OR p_job.kind<>'PROCESS_INBOX'
          OR (p_job.workspace_id,p_job.inbox_id,p_job.connection_id)
              IS DISTINCT FROM (p_event.workspace_id,p_event.id,p_event.connection_id)
          THEN 'EVENT_NOT_REPLAYABLE'
        WHEN p_event.status IN ('PROCESSED','IGNORED') AND p_job.status='SUCCEEDED' THEN NULL
        WHEN p_event.status<>'PENDING' OR p_job.status<>'READY'
          OR (p_job.error_code IS NOT NULL AND p_job.error_code NOT IN ('DEPENDENCY_TIMEOUT','DEPENDENCY_UNAVAILABLE'))
          THEN 'EVENT_NOT_REPLAYABLE'
        WHEN p_job.attempt_count>=5
          OR p_job.first_started_at+interval '15 minutes'<=p_as_of THEN 'RETRY_EXHAUSTED'
      END
      $$""",
    "platform.ops_retry_job(uuid,uuid,text,timestamptz)": """
      CREATE FUNCTION platform.ops_retry_job(
        p_workspace uuid,p_target uuid,p_expected text,p_expires_at timestamptz
      )
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      DECLARE job platform.messaging_jobs%ROWTYPE; box app.outbox_events%ROWTYPE;
        owner_id uuid; reason text;
      BEGIN
        SELECT * INTO job FROM platform.messaging_jobs
          WHERE (workspace_id,id)=(p_workspace,p_target) FOR UPDATE;
        IF NOT FOUND THEN
          RETURN jsonb_build_object('status','DENIED','reason_code','TARGET_NOT_FOUND','result_id',NULL);
        END IF;
        SELECT * INTO box FROM app.outbox_events
          WHERE (workspace_id,id,connection_id)=(job.workspace_id,job.outbox_id,job.connection_id) FOR UPDATE;
        reason:=platform.ops_retry_reason(job,box,clock_timestamp());
        IF reason IS NULL AND p_expected IS DISTINCT FROM job.version::text THEN reason:='STALE_TARGET'; END IF;
        IF reason IS NULL THEN
          SELECT actor_user_account_id INTO owner_id FROM platform.messaging_command_receipts
            WHERE (workspace_id,outbox_id)=(job.workspace_id,job.outbox_id);
          IF owner_id IS NULL OR platform.messaging_lock_owner(job.workspace_id,owner_id) IS NOT TRUE THEN
            reason:='OWNER_RIGHTS_REQUIRED';
          ELSE
            PERFORM 1 FROM app.channel_connections c JOIN app.businesses b
              ON (b.workspace_id,b.id)=(c.workspace_id,c.business_id)
              WHERE (c.workspace_id,c.id)=(job.workspace_id,job.connection_id)
                AND c.status='ACTIVE' AND b.status='ACTIVE' FOR SHARE OF b,c;
            IF NOT FOUND THEN reason:='ROUTE_UNAVAILABLE'; END IF;
          END IF;
        END IF;
        -- Re-evaluate the retry horizon after the origin-owner and route lock waits.
        IF reason IS NULL THEN reason:=platform.ops_retry_reason(job,box,clock_timestamp()); END IF;
        PERFORM platform.ops_recovery_check_expiry(p_expires_at);
        IF reason IS NOT NULL THEN
          RETURN jsonb_build_object('status','DENIED','reason_code',reason,'result_id',NULL,
            'job_id',job.id,'outbox_id',box.id,'domain_correlation_id',job.correlation_id);
        END IF;
        -- Only wake existing work. Lease, attempt, outbox and provider permits remain worker-owned.
        UPDATE platform.messaging_jobs SET available_at=clock_timestamp(),version=version+1
          WHERE (workspace_id,id)=(job.workspace_id,job.id) AND available_at>clock_timestamp();
        RETURN jsonb_build_object('status','ACCEPTED','reason_code','RETRY_SCHEDULED','result_id',job.id,
          'job_id',job.id,'outbox_id',box.id,'message_id',box.message_id,'domain_correlation_id',job.correlation_id);
      END $$""",
    "platform.ops_replay_event(uuid,uuid,text,timestamptz)": """
      CREATE FUNCTION platform.ops_replay_event(
        p_workspace uuid,p_target uuid,p_expected text,p_expires_at timestamptz
      )
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      DECLARE event platform.inbox_events%ROWTYPE; job platform.messaging_jobs%ROWTYPE;
        reply platform.quote_reply_events%ROWTYPE; quote_result jsonb; conversation_id uuid; reason text;
      BEGIN
        -- Same order as the regular Inbox handler: job before event.
        SELECT * INTO job FROM platform.messaging_jobs
          WHERE (workspace_id,inbox_id)=(p_workspace,p_target) AND kind='PROCESS_INBOX' FOR UPDATE;
        SELECT * INTO event FROM platform.inbox_events
          WHERE (workspace_id,id)=(p_workspace,p_target) FOR UPDATE;
        IF NOT FOUND THEN
          RETURN jsonb_build_object('status','DENIED','reason_code','TARGET_NOT_FOUND','result_id',NULL);
        END IF;
        reason:=platform.ops_replay_reason(event,job,clock_timestamp());
        IF reason IS NULL AND p_expected IS DISTINCT FROM event.version::text THEN reason:='STALE_TARGET'; END IF;
        IF reason IS NULL AND event.status='PENDING' THEN
          PERFORM 1 FROM app.channel_connections c JOIN app.businesses b
            ON (b.workspace_id,b.id)=(c.workspace_id,c.business_id)
            WHERE (c.workspace_id,c.id)=(event.workspace_id,event.connection_id)
              AND c.status='ACTIVE' AND b.status='ACTIVE' FOR SHARE OF b,c;
          IF NOT FOUND THEN reason:='ROUTE_UNAVAILABLE'; END IF;
        END IF;
        IF reason IS NULL THEN reason:=platform.ops_replay_reason(event,job,clock_timestamp()); END IF;
        PERFORM platform.ops_recovery_check_expiry(p_expires_at);
        IF reason IS NOT NULL THEN
          RETURN jsonb_build_object('status','DENIED','reason_code',reason,'result_id',NULL,
            'job_id',job.id,'inbox_id',event.id,'domain_correlation_id',event.correlation_id);
        END IF;
        IF event.status='PENDING' THEN
          -- The regular claim and Inbox handler still own processing of the same saved event.
          UPDATE platform.messaging_jobs SET available_at=clock_timestamp(),version=version+1
            WHERE (workspace_id,id)=(job.workspace_id,job.id) AND available_at>clock_timestamp();
          RETURN jsonb_build_object('status','ACCEPTED','reason_code','REPLAY_SCHEDULED','result_id',event.id,
            'job_id',job.id,'inbox_id',event.id,'domain_correlation_id',event.correlation_id);
        END IF;
        -- A processed event returns its persisted result and domain identities without reapplying it.
        SELECT m.conversation_id INTO conversation_id FROM app.messages m
          WHERE (m.workspace_id,m.id,m.connection_id)=(event.workspace_id,event.message_id,event.connection_id);
        SELECT * INTO reply FROM platform.quote_reply_events r
          WHERE (r.workspace_id,r.inbox_id,r.message_id)=(event.workspace_id,event.id,event.message_id)
            AND r.outcome<>'CANDIDATE';
        IF FOUND THEN quote_result:=platform.quote_reply_result(reply); END IF;
        RETURN jsonb_build_object('status','COMPLETED','reason_code','ALREADY_APPLIED',
          'result_id',coalesce(event.message_id,event.id),'job_id',job.id,'inbox_id',event.id,
          'message_id',event.message_id,'domain_correlation_id',event.correlation_id,
          'event_result',event.result_code,'domain_ids',jsonb_strip_nulls(jsonb_build_object(
            'conversation_id',conversation_id,'quote_id',(quote_result->>'quote_id')::uuid,
            'acceptance_id',(quote_result->>'acceptance_id')::uuid,'order_id',(quote_result->>'order_id')::uuid,
            'session_id',(quote_result->>'session_id')::uuid)));
      END $$""",
}

C7_DEFINITIONS = {
    "platform.ops_resync_payment_version(platform.payment_reconciliation_inbox)": r"""CREATE FUNCTION platform.ops_resync_payment_version(
      q platform.payment_reconciliation_inbox
    ) RETURNS text LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      SELECT encode(sha256(convert_to(jsonb_build_array(
        q.id,q.status,q.attempts,q.reason,q.attempt_id,q.lease_token,
        q.notified_event,extract(epoch FROM q.notified_at),
        extract(epoch FROM q.available_at),extract(epoch FROM q.deadline),
        extract(epoch FROM q.lease_until),q.observed_amount_minor,q.observed_currency
      )::text,'UTF8')),'hex')
    $$""",
    "platform.ops_resync_payment_ready(platform.payment_reconciliation_inbox,timestamptz)": r"""CREATE FUNCTION platform.ops_resync_payment_ready(
      q platform.payment_reconciliation_inbox,p_now timestamptz
    ) RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      SELECT q.kind='PAYMENT' AND q.attempts<6 AND (q.attempts=0 OR q.deadline>p_now)
        AND (
          q.status='READY'
          OR (q.status='REVIEW' AND q.attempts=0 AND q.reason='GET_UNAVAILABLE')
        )
    $$""",
    "platform.ops_resync_payment_claim(uuid,uuid,text,jsonb,uuid,timestamptz)": r"""CREATE FUNCTION platform.ops_resync_payment_claim(
      p_workspace uuid,p_target uuid,p_version text,p_shops jsonb,p_previous_lease uuid,
      p_expires_at timestamptz
    ) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE q platform.payment_reconciliation_inbox%ROWTYPE; moment timestamptz;
    BEGIN
      IF current_database()<>'asm_test' OR coalesce(current_setting('asm.actor_kind',true),'')<>''
        OR jsonb_typeof(p_shops) IS DISTINCT FROM 'array' THEN
        RETURN jsonb_build_object('status','DENIED','reason_code','ACCESS_DENIED','result_id',NULL);
      END IF;
      SELECT inbox.* INTO q
      FROM platform.payment_reconciliation_inbox inbox
      JOIN platform.payment_checkout_test_shops binding USING(workspace_id,business_id,shop_id)
      JOIN app.payment_checkout_attempts checkout
        ON (checkout.workspace_id,checkout.business_id,checkout.shop_id,checkout.provider_id)
          =(inbox.workspace_id,inbox.business_id,inbox.shop_id,inbox.object_id)
        AND checkout.first_request_at IS NOT NULL
        AND (inbox.attempt_id IS NULL OR inbox.attempt_id=checkout.id)
      WHERE (inbox.workspace_id,inbox.id)=(p_workspace,p_target) AND inbox.kind='PAYMENT'
        AND EXISTS (
          SELECT 1
          FROM jsonb_to_recordset(p_shops) AS cfg(workspace_id uuid,business_id uuid,shop_id text)
          WHERE (cfg.workspace_id,cfg.business_id,cfg.shop_id)
            =(binding.workspace_id,binding.business_id,binding.shop_id)
        )
      FOR UPDATE OF inbox;
      IF NOT FOUND THEN
        RETURN jsonb_build_object('status','DENIED','reason_code','ACCESS_DENIED','result_id',NULL);
      END IF;
      PERFORM platform.ops_recovery_check_expiry(p_expires_at);
      moment:=clock_timestamp();
      IF p_previous_lease IS NULL THEN
        IF platform.ops_resync_payment_version(q) IS DISTINCT FROM p_version THEN
          RETURN jsonb_build_object('status','DENIED','reason_code','STALE_TARGET','result_id',NULL);
        END IF;
        IF platform.ops_resync_payment_ready(q,moment) IS NOT TRUE THEN
          RETURN jsonb_build_object('status','DENIED','reason_code','PAYMENT_NOT_READY','result_id',NULL);
        END IF;
      ELSE
        -- The existing receipt can recover only its own expired GET lease.
        IF q.lease_token IS DISTINCT FROM p_previous_lease OR q.lease_until>moment THEN
          RETURN jsonb_build_object('status','UNKNOWN','reason_code','STALE_TARGET','result_id',NULL);
        END IF;
        IF q.attempts>=6 THEN
          RETURN jsonb_build_object('status','UNKNOWN','reason_code','GET_UNAVAILABLE','result_id',NULL);
        END IF;
      END IF;
      UPDATE platform.payment_reconciliation_inbox SET status='LEASED',attempts=q.attempts+1,
        deadline=CASE WHEN q.attempts=0 AND q.deadline<=moment
          THEN moment+interval '24 hours' ELSE q.deadline END,
        lease_token=gen_random_uuid(),lease_until=moment+interval '30 seconds'
      WHERE id=q.id RETURNING * INTO q;
      RETURN jsonb_build_object(
        'status','IN_PROGRESS','reason_code','OBSERVING','lease_until',q.lease_until,
        'claim',jsonb_build_object(
          'id',q.id,'lease_token',q.lease_token,'workspace_id',q.workspace_id,'business_id',q.business_id,
          'shop_id',q.shop_id,'kind',q.kind,'object_id',q.object_id
        )
      );
    END $$""",
    "platform.ops_resync_payment_finish(uuid,uuid,uuid,jsonb,timestamptz)": r"""CREATE FUNCTION platform.ops_resync_payment_finish(
      p_workspace uuid,p_target uuid,p_lease uuid,p_observation jsonb,p_expires_at timestamptz
    ) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE q platform.payment_reconciliation_inbox%ROWTYPE;
      disposition text; reason text; movement uuid;
    BEGIN
      SELECT * INTO q FROM platform.payment_reconciliation_inbox
      WHERE (workspace_id,id)=(p_workspace,p_target) AND kind='PAYMENT'
        AND status='LEASED' AND lease_token=p_lease FOR UPDATE;
      IF NOT FOUND THEN
        RETURN jsonb_build_object('status','UNKNOWN','reason_code','STALE_TARGET','result_id',NULL);
      END IF;
      PERFORM platform.ops_recovery_check_expiry(p_expires_at);
      disposition:=platform.payment_reconciliation_finish(q.id,p_lease,p_observation);
      IF disposition='STALE' THEN
        RETURN jsonb_build_object('status','UNKNOWN','reason_code','STALE_TARGET','result_id',NULL);
      END IF;
      SELECT inbox.reason INTO reason FROM platform.payment_reconciliation_inbox inbox WHERE id=q.id;
      IF disposition='IGNORED' AND reason IS NULL THEN
        RETURN jsonb_build_object('status','COMPLETED','reason_code','PAYMENT_CANCELED','result_id',NULL);
      END IF;
      IF disposition='DONE' AND reason IS NULL THEN
        SELECT id INTO movement FROM app.payment_movements
        WHERE (workspace_id,business_id,shop_id,provider_id)=(q.workspace_id,q.business_id,q.shop_id,q.object_id)
          AND provider='YOOKASSA' AND test AND kind='PAYMENT' AND credited;
        IF FOUND THEN
          RETURN jsonb_build_object('status','COMPLETED','reason_code','PAYMENT_CONFIRMED','result_id',movement);
        END IF;
      END IF;
      RETURN jsonb_build_object(
        'status','UNKNOWN','reason_code',coalesce(reason,'UNCONFIRMED_PAYMENT'),'result_id',NULL
      );
    END $$""",
}


DIAGNOSTICS = "platform.ops_recovery_diagnostics(text,uuid,uuid)"

C4_DEFINITIONS = {
    DIAGNOSTICS: """CREATE FUNCTION platform.ops_recovery_diagnostics(
      p_hash text,p_workspace uuid,p_job uuid
    )
      RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      DECLARE locked platform.auth_sessions%ROWTYPE; moment timestamptz;
        workspace_status text;
      BEGIN
        locked := platform.ops_require_session(p_hash);
        SELECT status INTO workspace_status FROM platform.workspaces WHERE id=p_workspace;
        IF NOT FOUND OR (p_job IS NOT NULL AND NOT EXISTS (
          SELECT 1 FROM platform.messaging_jobs j WHERE (j.workspace_id,j.id)=(p_workspace,p_job)
        )) THEN RAISE EXCEPTION 'NOT_FOUND' USING ERRCODE='P3201'; END IF;
        moment := clock_timestamp();

        RETURN (
          WITH job_incidents AS (
            SELECT j.id FROM platform.messaging_jobs j
            LEFT JOIN app.outbox_events b ON (b.workspace_id,b.id,b.connection_id)
              =(j.workspace_id,j.outbox_id,j.connection_id)
            WHERE p_job IS NULL AND j.workspace_id=p_workspace AND (
              j.status='DEAD' OR (j.status='RUNNING' AND j.lease_until<=moment)
              OR b.status IN ('DISPATCHING','UNKNOWN')
              OR (j.status='READY' AND j.error_code IN ('DEPENDENCY_TIMEOUT','DEPENDENCY_UNAVAILABLE'))
            )
            ORDER BY coalesce(b.completed_at,b.dispatch_started_at,j.completed_at,
              CASE WHEN j.status='RUNNING' THEN j.lease_until ELSE j.first_started_at END,
              j.created_at) DESC,j.id DESC
            LIMIT 20
          ), resumed_jobs AS (
            SELECT j.id FROM platform.messaging_jobs j
            WHERE p_job IS NULL AND j.workspace_id=p_workspace AND j.status='SUCCEEDED' AND EXISTS (
              SELECT 1 FROM platform.ops_recovery_receipts r
              WHERE (r.workspace_id,r.target_id,r.action,r.status)
                =(j.workspace_id,j.id,'retry','ACCEPTED')
            )
            ORDER BY j.completed_at DESC,j.id DESC LIMIT 10
          ), job_ids AS (
            SELECT id FROM job_incidents UNION SELECT id FROM resumed_jobs
            UNION SELECT p_job WHERE p_job IS NOT NULL
          ), job_rows AS (
            SELECT 1 AS kind_order,CASE WHEN j.status='SUCCEEDED' THEN 1 ELSE 0 END AS priority,
              j.id, observed.occurred_at,
              jsonb_build_object(
                'kind','job','id',j.id,'subject_id',coalesce(j.outbox_id,j.inbox_id),
                'state',CASE WHEN b.status IN ('DISPATCHING','UNKNOWN') THEN b.status ELSE j.status END,
                'reason_code',CASE
                  WHEN b.status='UNKNOWN' THEN 'UNKNOWN_EXTERNAL_RESULT'
                  WHEN b.status='DISPATCHING' THEN 'EXTERNAL_CALL_STARTED'
                  WHEN j.status='RUNNING' THEN CASE WHEN j.lease_until<=moment
                    THEN 'LEASE_EXPIRED' ELSE 'IN_PROGRESS' END
                  WHEN j.status='SUCCEEDED' THEN 'COMPLETED'
                  WHEN j.error_code IN ('NOT_ALLOWED','RETRY_EXHAUSTED','DEPENDENCY_TIMEOUT',
                    'DEPENDENCY_UNAVAILABLE','UNKNOWN_EXTERNAL_RESULT','INVALID_INPUT',
                    'MESSAGE_ID_CONFLICT','CONVERSATION_IDENTITY_CONFLICT','CONTEXT_INPUT_PENDING')
                    THEN j.error_code ELSE 'UNKNOWN_REASON' END,
                'occurred_at',observed.occurred_at,'correlation_id',j.correlation_id,
                'version',j.version::text,'job_kind',j.kind,
                'action',CASE WHEN j.kind='SEND_MANUAL_TEXT' THEN 'retry' END,
                'blocked_reason',CASE WHEN j.kind='SEND_MANUAL_TEXT' THEN
                  platform.ops_retry_reason(j,b,moment) END,
                'external_started_at',b.dispatch_started_at,'delivery_status',b.status,
                'payment',NULL,'ai',CASE WHEN ar.id IS NOT NULL THEN jsonb_build_object(
                  'run_id',ar.id,'status',CASE WHEN ar.selected_at IS NULL THEN 'IN_PROGRESS' ELSE 'SELECTED' END,
                  'selected_at',ar.selected_at,'tool_reads',ar.reads_used,
                  'provider_outcome',CASE WHEN provider.outcome IN ('OUTPUT','TOOLS','REFUSAL','TRUNCATED','ERROR','UNKNOWN')
                    THEN provider.outcome END,'provider_observed_at',provider.completed_at
                ) END
              ) AS item
            FROM job_ids picked JOIN platform.messaging_jobs j
              ON (j.workspace_id,j.id)=(p_workspace,picked.id)
            LEFT JOIN app.outbox_events b ON (b.workspace_id,b.id,b.connection_id)
              =(j.workspace_id,j.outbox_id,j.connection_id)
            LEFT JOIN platform.ai_deliveries d ON (d.workspace_id,d.send_job_id)=(j.workspace_id,j.id)
            LEFT JOIN LATERAL (
              SELECT r.id,r.workspace_id,r.selected_at,r.reads_used FROM platform.ai_runs r
              WHERE r.workspace_id=j.workspace_id AND (r.job_id=j.id OR r.id=d.run_id)
              ORDER BY (r.job_id=j.id) DESC LIMIT 1
            ) ar ON true
            LEFT JOIN LATERAL (
              SELECT c.completion->>'kind' AS outcome,c.completed_at
              FROM platform.ai_provider_calls c WHERE (c.workspace_id,c.run_id)=(ar.workspace_id,ar.id)
              ORDER BY c.sequence DESC LIMIT 1
            ) provider ON true
            CROSS JOIN LATERAL (
              SELECT coalesce(b.completed_at,b.dispatch_started_at,j.completed_at,
                CASE WHEN j.status='RUNNING' AND j.lease_until<=moment
                  THEN j.lease_until ELSE j.first_started_at END,
                j.created_at) AS occurred_at
            ) observed
          ), event_targets AS (
            SELECT e.id,coalesce(e.completed_at,e.received_at) AS occurred_at,
              CASE WHEN e.status IN ('PENDING','FAILED') THEN 0 ELSE 1 END AS priority
            FROM platform.inbox_events e WHERE p_job IS NULL AND e.workspace_id=p_workspace
            ORDER BY priority,occurred_at DESC,e.id DESC LIMIT 20
          ), event_rows AS (
            SELECT 2 AS kind_order,picked.priority,e.id,picked.occurred_at,
              jsonb_build_object(
                'kind','event','id',e.id,'state',e.status,'subject_id',e.message_id,
                'reason_code',CASE WHEN e.status='PENDING' THEN 'AWAITING_PROCESSING'
                  WHEN e.result_code IN ('PROCESSED','DUPLICATE','IGNORED_NATIVE_OWNER_MESSAGE',
                    'IGNORED_MESSAGE_EDITED','IGNORED_MESSAGE_DELETED','IGNORED_UNSUPPORTED',
                    'MESSAGE_ID_CONFLICT','CONVERSATION_IDENTITY_CONFLICT','RETRY_EXHAUSTED',
                    'DEPENDENCY_TIMEOUT','DEPENDENCY_UNAVAILABLE','INVALID_INPUT') THEN e.result_code
                  ELSE 'UNKNOWN_REASON' END,
                'occurred_at',picked.occurred_at,'correlation_id',e.correlation_id,
                'version',e.version::text,'action','replay','job_kind',j.kind,
                'blocked_reason',platform.ops_replay_reason(e,j,moment),
                'external_started_at',NULL,'delivery_status',NULL,'ai',NULL,'payment',NULL
              ) AS item
            FROM event_targets picked JOIN platform.inbox_events e ON (e.workspace_id,e.id)=(p_workspace,picked.id)
            LEFT JOIN platform.messaging_jobs j ON (j.workspace_id,j.inbox_id,j.connection_id)
              =(e.workspace_id,e.id,e.connection_id) AND j.kind='PROCESS_INBOX'
          ), payment_targets AS (
            SELECT q.id,CASE WHEN q.status IN ('READY','LEASED','REVIEW') THEN 0 ELSE 1 END AS priority
            FROM platform.payment_reconciliation_inbox q
            WHERE p_job IS NULL AND q.workspace_id=p_workspace AND q.kind='PAYMENT'
            ORDER BY priority,q.id DESC LIMIT 20
          ), payment_rows AS (
            SELECT 3 AS kind_order,picked.priority,q.id,observed.occurred_at,
              jsonb_build_object(
                'kind','payment','id',q.id,'state',q.status,'subject_id',a.id,
                'reason_code',coalesce(q.reason,CASE
                  WHEN q.status='DONE' THEN 'RECONCILED'
                  WHEN q.status='IGNORED' THEN 'PAYMENT_CANCELED'
                  WHEN a.id IS NULL THEN 'UNBOUND_PAYMENT'
                  WHEN q.status='READY' THEN 'OBSERVATION_PENDING'
                  WHEN q.status='LEASED' THEN 'OBSERVATION_IN_PROGRESS'
                  ELSE 'PAYMENT_UNVERIFIED' END),
                'occurred_at',observed.occurred_at,'correlation_id',send.correlation_id,
                'version',platform.ops_resync_payment_version(q),'action','resync',
                'blocked_reason',CASE WHEN a.id IS NULL THEN 'UNBOUND_PAYMENT'
                  WHEN NOT platform.ops_resync_payment_ready(q,moment) THEN 'PAYMENT_NOT_READY' END,
                'external_started_at',NULL,'delivery_status',NULL,'job_kind',NULL,'ai',NULL,
                'payment',jsonb_build_object('business_id',q.business_id,'attempt_id',a.id,
                  'attempt_status',a.status,'checkout_provider_status',a.provider_status,
                  'reconciliation_provider_status',CASE
                    WHEN q.status='DONE' AND m.id IS NOT NULL THEN 'succeeded'
                    WHEN q.status='IGNORED' AND q.reason IS NULL THEN 'canceled' END,
                  'reconciliation_observed_at',CASE WHEN q.status='DONE' THEN m.verified_at END)
              ) AS item
            FROM payment_targets picked JOIN platform.payment_reconciliation_inbox q ON q.id=picked.id
            LEFT JOIN app.payment_checkout_attempts a
              ON (a.workspace_id,a.business_id,a.shop_id,a.provider_id)=(q.workspace_id,q.business_id,q.shop_id,q.object_id)
              AND a.first_request_at IS NOT NULL AND (q.attempt_id IS NULL OR q.attempt_id=a.id)
            LEFT JOIN platform.messaging_jobs send ON (send.workspace_id,send.id)=(a.workspace_id,a.send_job_id)
            LEFT JOIN app.payment_movements m
              ON (m.workspace_id,m.business_id,m.attempt_id,m.shop_id,m.provider_id,m.kind)
                 =(a.workspace_id,a.business_id,a.id,a.shop_id,a.provider_id,'PAYMENT')
            CROSS JOIN LATERAL (
              SELECT coalesce(CASE WHEN q.status='DONE' THEN m.verified_at END,
                q.notified_at,uuid_extract_timestamp(q.id),q.available_at) AS occurred_at
            ) observed
          ), items AS (
            SELECT * FROM job_rows UNION ALL SELECT * FROM event_rows UNION ALL SELECT * FROM payment_rows
          )
          SELECT jsonb_build_object(
            'as_of',moment,
            'permissions',ARRAY(
              SELECT p.action FROM platform.ops_recovery_permissions p
              WHERE (p.user_account_id,p.workspace_id)=(locked.user_account_id,p_workspace)
                AND p.revoked_at IS NULL AND p.granted_at<=moment AND workspace_status='ACTIVE'
              ORDER BY p.action
            ),
            'items',coalesce(jsonb_agg(item ORDER BY kind_order,priority,occurred_at DESC,id),'[]'::jsonb)
          ) FROM items
        );
      END $$""",
}

C4_RUNTIME_FUNCTIONS = (DIAGNOSTICS,)

DEFINITIONS = C2_DEFINITIONS | C3_DEFINITIONS | C7_DEFINITIONS | C4_DEFINITIONS
RUNTIME_FUNCTIONS = (COMMAND, FINISH, *C4_RUNTIME_FUNCTIONS)


def previous_sql():
    from pathlib import Path

    from alembic.script import ScriptDirectory

    scripts = op.get_context().script or ScriptDirectory(str(Path(__file__).resolve().parents[1]))
    previous = scripts.get_revision(down_revision).module
    prior, profile, callers, replace = previous.previous_sql()
    profile, callers = previous.schema_sql(prior, profile, callers, replace)
    require_session = replace(
        prior.DEFINITIONS[REQUIRE_SESSION],
        "CREATE FUNCTION platform.ops_require_session",
        "CREATE OR REPLACE FUNCTION platform.ops_require_session",
    )
    return previous, profile, callers | {REQUIRE_SESSION: require_session}, replace


def schema_sql(previous, profile, callers, replace):
    new_callers = {
        name: sql.replace(previous.PROFILE, PROFILE).replace("'0054'", "'0055'")
        for name, sql in callers.items()
    }
    new_callers[REQUIRE_SESSION] = replace(
        new_callers[REQUIRE_SESSION],
        "        RETURN locked;",
        "        PERFORM platform.ops_recovery_check_expiry(locked.expires_at);\n        RETURN locked;",
    )
    rows = []
    for signature, sql in ({previous.PROFILE: profile} | new_callers | DEFINITIONS).items():
        header, body, _ = sql.split("$$")
        old = re.search(r"\('" + re.escape(signature) + r"',[a-f0-9'\w,]+\),", profile)
        if old is not None:
            profile = replace(profile, old.group(), "")
        allowed = signature in RUNTIME_FUNCTIONS or (
            old is not None and old.group().endswith(",true),")
        )
        language = "plpgsql" if "LANGUAGE plpgsql" in header else "sql"
        volatility = "i" if " IMMUTABLE " in header else "s" if " STABLE " in header else "v"
        definer = str("SECURITY DEFINER" in header).lower()
        rows.append(
            f"('{signature}','{hashlib.sha256(body.encode()).hexdigest()}',"
            f"'{language}',{definer},'{volatility}',{str(allowed).lower()})"
        )
    profile = replace(profile, previous.PROFILE, PROFILE)
    profile = profile.replace(" AS (VALUES ", " AS (VALUES " + ",\n".join(rows) + ",\n", 1)
    added_functions = len(DEFINITIONS) + 1
    profile = replace(profile, "FROM functions)=575", f"FROM functions)={575 + added_functions}")
    profile = replace(profile, "FROM expected)=574", f"FROM expected)={574 + added_functions}")
    tables = "".join(
        f"('{name}',ARRAY[{','.join(map(repr, columns))}]::text[]),\n"
        for name, columns in TABLE_COLUMNS.items()
    )
    profile = replace(
        profile, "('platform.workspaces',ARRAY", tables + "('platform.workspaces',ARRAY"
    )
    outbox = re.search(r"\('app.outbox_events',ARRAY\[[^\]]+\]::text\[\]\)", profile)
    assert outbox is not None
    marker = outbox.group()
    profile = replace(
        profile, marker, marker.replace("]::text[]", ",'dispatch_started_at']::text[]")
    )
    profile = replace(profile, "FROM tables)=125", f"FROM tables)={125 + len(TABLES)}")
    return profile.replace(PREVIOUS_NONFUNCTION, NONFUNCTION).replace(
        "'0054'", "'0055'"
    ), new_callers


def upgrade():
    for table, statement in TABLES.items():
        op.execute(statement)
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY ops_recovery_migrator ON {table} TO asm_migrator USING(true) WITH CHECK(true)"
        )
        op.execute(f"REVOKE ALL ON {table} FROM PUBLIC,asm_runtime")
    op.execute(
        "CREATE INDEX ops_recovery_audit_receipt_idx ON platform.ops_recovery_audit(receipt_id,id)"
    )
    op.execute("""ALTER TABLE app.outbox_events ADD COLUMN dispatch_started_at timestamptz
      CHECK (isfinite(dispatch_started_at))""")
    previous, profile, callers, replace = previous_sql()
    profile, new_callers = schema_sql(previous, profile, callers, replace)
    for sql in (*DEFINITIONS.values(), *new_callers.values(), profile):
        op.execute(sql)
    op.execute("""CREATE TRIGGER ops_capture_dispatch_started_at
      BEFORE UPDATE OF status,attempt_id ON app.outbox_events
      FOR EACH ROW WHEN (
        NEW.status='DISPATCHING' AND
        (OLD.status IS DISTINCT FROM NEW.status OR OLD.attempt_id IS DISTINCT FROM NEW.attempt_id)
      )
      EXECUTE FUNCTION platform.ops_capture_dispatch_started_at()""")
    for function in (*DEFINITIONS, PROFILE):
        op.execute(f"REVOKE ALL ON FUNCTION {function} FROM PUBLIC,asm_runtime")
    for function in RUNTIME_FUNCTIONS:
        op.execute(f"GRANT EXECUTE ON FUNCTION {function} TO asm_runtime")


def downgrade():
    op.execute(
        "LOCK TABLE platform.ops_recovery_permissions,platform.ops_recovery_receipts,"
        "platform.ops_recovery_audit,app.outbox_events IN ACCESS EXCLUSIVE MODE"
    )
    op.execute("""DO $$ BEGIN
      IF EXISTS (SELECT 1 FROM platform.ops_recovery_permissions)
        OR EXISTS (SELECT 1 FROM platform.ops_recovery_receipts)
        OR EXISTS (SELECT 1 FROM platform.ops_recovery_audit)
        OR EXISTS (SELECT 1 FROM app.outbox_events WHERE dispatch_started_at IS NOT NULL)
      THEN RAISE EXCEPTION 'OPS_RECOVERY_DURABLE_DATA' USING ERRCODE='55000';
      END IF;
    END $$""")
    _, _, callers, _ = previous_sql()
    for sql in callers.values():
        op.execute(sql)
    op.execute(f"DROP FUNCTION {PROFILE}")
    op.execute("DROP TRIGGER ops_capture_dispatch_started_at ON app.outbox_events")
    for function in reversed(DEFINITIONS):
        op.execute(f"DROP FUNCTION {function}")
    op.execute("ALTER TABLE app.outbox_events DROP COLUMN dispatch_started_at")
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE {table}")
