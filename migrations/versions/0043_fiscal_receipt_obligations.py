"""Project verified money into scoped synthetic MANUAL_OWNER receipt obligations."""

import hashlib
import re

from alembic import op

revision = "0043"
down_revision = "0042"
branch_labels = None
depends_on = None

PROFILE = "platform.fiscal_receipt_schema_profile()"
NONFUNCTION = "ddb444ec56b76af1ed74b87f700c4b573c37b0e0a751f6a956225e3b81839ff6"
PROFILES = "platform.fiscal_receipt_profiles"
REQUISITES = "platform.fiscal_receipt_requisites"
RECEIPTS = "platform.fiscal_receipt_obligations"
EVIDENCE = "platform.fiscal_receipt_evidence"
COMMANDS = "platform.fiscal_receipt_commands"
PROVIDER_MOVEMENTS = "app.payment_movements"

PROFILE_AT = "platform.fiscal_receipt_profile_at(uuid,uuid,timestamptz)"
POST_GATE = "platform.fiscal_post_gate(uuid,uuid,uuid,text)"
PROJECT = "platform.fiscal_receipt_project(integer)"
SCOPE = "platform.fiscal_receipt_scope(platform.fiscal_receipt_obligations)"
PUBLIC_ITEM = "platform.fiscal_receipt_public_item(platform.fiscal_receipt_obligations)"
OWNER_READ = "platform.fiscal_receipts_owner(jsonb,uuid)"
OWNER_TASKS = "platform.fiscal_receipt_tasks_owner(uuid,uuid)"
OWNER_COMMAND = "platform.fiscal_receipt_owner_command(jsonb,uuid,uuid,text,text,jsonb)"

TABLES = {
    PROFILES: r"""CREATE TABLE platform.fiscal_receipt_profiles (
      workspace_id uuid NOT NULL,
      business_id uuid NOT NULL,
      id uuid NOT NULL DEFAULT uuidv7(),
      effective_from timestamptz NOT NULL CHECK(isfinite(effective_from)),
      responsible_id uuid NOT NULL,
      route text NOT NULL DEFAULT 'MANUAL_OWNER' CHECK(route='MANUAL_OWNER'),
      status text NOT NULL DEFAULT 'ACTIVE' CHECK(status IN ('ACTIVE','SUSPENDED')),
      prepayment_minutes integer CHECK(prepayment_minutes BETWEEN 1 AND 43200),
      refund_minutes integer CHECK(refund_minutes BETWEEN 1 AND 43200),
      offset_minutes integer CHECK(offset_minutes BETWEEN 1 AND 43200),
      correction_minutes integer CHECK(correction_minutes BETWEEN 1 AND 43200),
      requires_delivery boolean NOT NULL DEFAULT false,
      checkout_details_required boolean NOT NULL DEFAULT false,
      refund_details_required boolean NOT NULL DEFAULT false,
      PRIMARY KEY(workspace_id,business_id,id),
      UNIQUE(workspace_id,business_id,effective_from),
      FOREIGN KEY(workspace_id,business_id) REFERENCES app.businesses(workspace_id,id),
      FOREIGN KEY(workspace_id,responsible_id) REFERENCES platform.workspace_memberships(workspace_id,user_account_id),
      CHECK(offset_minutes IS NULL OR prepayment_minutes IS NOT NULL)
    )""",
    REQUISITES: r"""CREATE TABLE platform.fiscal_receipt_requisites (
      workspace_id uuid NOT NULL,
      business_id uuid NOT NULL,
      client_id uuid NOT NULL,
      profile_id uuid NOT NULL,
      verified_at timestamptz NOT NULL CHECK(isfinite(verified_at)),
      PRIMARY KEY(workspace_id,business_id,client_id,profile_id),
      FOREIGN KEY(workspace_id,business_id,profile_id)
        REFERENCES platform.fiscal_receipt_profiles(workspace_id,business_id,id),
      FOREIGN KEY(workspace_id,client_id) REFERENCES app.clients(workspace_id,id)
    )""",
    RECEIPTS: r"""CREATE TABLE platform.fiscal_receipt_obligations (
      workspace_id uuid NOT NULL,
      business_id uuid NOT NULL,
      id uuid NOT NULL DEFAULT uuidv7(),
      manual_movement_id uuid,
      provider_movement_id uuid,
      profile_version_id uuid,
      kind text NOT NULL CHECK(kind IN ('PREPAYMENT','REFUND','OFFSET','CORRECTION')),
      amount_minor bigint NOT NULL CHECK(amount_minor BETWEEN 1 AND 9999999999999),
      source_at timestamptz CHECK(isfinite(source_at)),
      due_at timestamptz CHECK(isfinite(due_at) AND due_at>source_at),
      status text NOT NULL CHECK(status IN ('REQUIRED','WAITING','FAILED','REGISTERED','DELIVERED','REVIEW')),
      error_code text,
      registered_by uuid,
      registered_at timestamptz CHECK(isfinite(registered_at) AND registered_at>=source_at),
      delivered_by uuid,
      delivered_at timestamptz CHECK(isfinite(delivered_at) AND delivered_at>=registered_at),
      PRIMARY KEY(workspace_id,business_id,id),
      FOREIGN KEY(workspace_id,business_id,manual_movement_id)
        REFERENCES platform.manual_payment_movements(workspace_id,business_id,id),
      FOREIGN KEY(workspace_id,business_id,provider_movement_id)
        REFERENCES app.payment_movements(workspace_id,business_id,id),
      FOREIGN KEY(workspace_id,business_id,profile_version_id)
        REFERENCES platform.fiscal_receipt_profiles(workspace_id,business_id,id),
      FOREIGN KEY(workspace_id,registered_by) REFERENCES platform.workspace_memberships(workspace_id,user_account_id),
      FOREIGN KEY(workspace_id,delivered_by) REFERENCES platform.workspace_memberships(workspace_id,user_account_id),
      CHECK((manual_movement_id IS NULL)<>(provider_movement_id IS NULL)),
      CHECK((profile_version_id IS NULL)=(due_at IS NULL)),
      CHECK(profile_version_id IS NOT NULL OR status='REVIEW'),
      CHECK((registered_by IS NULL)=(registered_at IS NULL)),
      CHECK((delivered_by IS NULL)=(delivered_at IS NULL)),
      CHECK(status NOT IN ('REGISTERED','DELIVERED') OR registered_at IS NOT NULL),
      CHECK((status='DELIVERED')=(delivered_at IS NOT NULL)),
      CHECK((status IN ('FAILED','REVIEW'))=(error_code IS NOT NULL)),
      CHECK(status<>'FAILED' OR error_code='TEST_PROCEDURE_FAILED'),
      CHECK(status<>'REVIEW' OR error_code IN (
        'HISTORICAL_PROFILE_UNKNOWN','HISTORICAL_OPERATION_TIME_UNKNOWN','FISCAL_PROFILE_ERROR')),
      CHECK((source_at IS NULL)=(error_code IS NOT DISTINCT FROM 'HISTORICAL_OPERATION_TIME_UNKNOWN')),
      CHECK(source_at IS NOT NULL OR (kind IN ('PREPAYMENT','REFUND') AND provider_movement_id IS NOT NULL
        AND due_at IS NULL AND registered_at IS NULL))
    )""",
    EVIDENCE: r"""CREATE TABLE platform.fiscal_receipt_evidence (
      workspace_id uuid NOT NULL,
      business_id uuid NOT NULL,
      receipt_id uuid NOT NULL,
      kind text NOT NULL CHECK(kind IN ('REGISTRATION','DELIVERY')),
      evidence_digest text PRIMARY KEY CHECK(evidence_digest ~ '^[0-9a-f]{64}$'),
      verified_at timestamptz NOT NULL CHECK(isfinite(verified_at)),
      UNIQUE(workspace_id,business_id,receipt_id,evidence_digest),
      FOREIGN KEY(workspace_id,business_id,receipt_id)
        REFERENCES platform.fiscal_receipt_obligations(workspace_id,business_id,id)
    )""",
    COMMANDS: r"""CREATE TABLE platform.fiscal_receipt_commands (
      workspace_id uuid NOT NULL,
      business_id uuid NOT NULL,
      receipt_id uuid NOT NULL,
      actor_id uuid NOT NULL,
      command_key text NOT NULL CHECK(command_key ~ '^[A-Za-z0-9._:-]{1,128}$'),
      command_hash text NOT NULL CHECK(command_hash ~ '^[0-9a-f]{64}$'),
      action text NOT NULL CHECK(action IN ('WAIT','FAIL','REGISTER','DELIVER','SERVICE_PERFORMED')),
      evidence_digest text,
      result_id uuid NOT NULL,
      recorded_at timestamptz NOT NULL CHECK(isfinite(recorded_at)),
      PRIMARY KEY(workspace_id,actor_id,command_key),
      FOREIGN KEY(workspace_id,business_id,receipt_id)
        REFERENCES platform.fiscal_receipt_obligations(workspace_id,business_id,id),
      FOREIGN KEY(workspace_id,business_id,result_id)
        REFERENCES platform.fiscal_receipt_obligations(workspace_id,business_id,id),
      FOREIGN KEY(workspace_id,business_id,receipt_id,evidence_digest)
        REFERENCES platform.fiscal_receipt_evidence(workspace_id,business_id,receipt_id,evidence_digest),
      FOREIGN KEY(workspace_id,actor_id) REFERENCES platform.workspace_memberships(workspace_id,user_account_id),
      CHECK((action IN ('REGISTER','DELIVER'))=(evidence_digest IS NOT NULL))
    )""",
}

INDEXES = (
    """CREATE UNIQUE INDEX fiscal_receipts_manual_fact
      ON platform.fiscal_receipt_obligations(workspace_id,business_id,manual_movement_id,kind)
      WHERE manual_movement_id IS NOT NULL""",
    """CREATE UNIQUE INDEX fiscal_receipts_provider_fact
      ON platform.fiscal_receipt_obligations(workspace_id,business_id,provider_movement_id,kind)
      WHERE provider_movement_id IS NOT NULL""",
    """CREATE INDEX fiscal_receipts_command_evidence
      ON platform.fiscal_receipt_commands(workspace_id,business_id,receipt_id,action)
      WHERE evidence_digest IS NOT NULL""",
)

FUNCTIONS = {
    PROFILE_AT: r"""CREATE FUNCTION platform.fiscal_receipt_profile_at(
      ws uuid,business uuid,moment timestamptz
    ) RETURNS platform.fiscal_receipt_profiles LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
      SELECT p.* FROM platform.fiscal_receipt_profiles p
      WHERE (p.workspace_id,p.business_id)=(ws,business) AND p.effective_from<=moment
      ORDER BY p.effective_from DESC LIMIT 1
    $$""",
    POST_GATE: r"""CREATE FUNCTION platform.fiscal_post_gate(
      ws uuid,business uuid,client uuid,operation text
    ) RETURNS text LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
    DECLARE p platform.fiscal_receipt_profiles%ROWTYPE; moment timestamptz:=clock_timestamp();
    BEGIN
      IF current_database()<>'asm_test' OR client IS NULL OR operation IS NULL
        OR operation NOT IN ('CHECKOUT','REFUND') THEN RETURN 'FISCAL_PROFILE_ERROR'; END IF;
      p:=platform.fiscal_receipt_profile_at(ws,business,moment);
      IF p.id IS NULL THEN
        IF EXISTS(SELECT 1 FROM platform.fiscal_receipt_profiles WHERE (workspace_id,business_id)=(ws,business))
          THEN RETURN 'FISCAL_PROFILE_ERROR'; END IF;
        -- Synthetic checkout and reconciliation predate enrollment in this pilot profile.
        RETURN NULL;
      END IF;
      IF p.status<>'ACTIVE' THEN RETURN 'FISCAL_PROFILE_ERROR'; END IF;
      IF (CASE operation WHEN 'CHECKOUT' THEN p.checkout_details_required ELSE p.refund_details_required END)
        AND NOT EXISTS(
          SELECT 1 FROM platform.fiscal_receipt_requisites r
          WHERE (r.workspace_id,r.business_id,r.client_id,r.profile_id)=(ws,business,client,p.id)
            AND r.verified_at BETWEEN p.effective_from AND moment
        ) THEN RETURN 'FISCAL_REQUISITE_REQUIRED'; END IF;
      RETURN NULL;
    END $$""",
    PROJECT: r"""CREATE FUNCTION platform.fiscal_receipt_project(p_limit integer)
    RETURNS integer LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE added integer;
    BEGIN
      PERFORM platform.turn_require_isolation();
      IF current_database() NOT IN ('asm_local','asm_test') OR coalesce(current_setting('asm.actor_kind',true),'')<>''
        OR p_limit IS NULL OR p_limit NOT BETWEEN 1 AND 100 THEN RETURN 0; END IF;
      WITH facts AS (
        SELECT m.workspace_id,m.business_id,m.id AS manual_id,NULL::uuid AS provider_id,m.recorded_at AS occurred_at,
          CASE m.kind WHEN 'PAYMENT' THEN 'PREPAYMENT' ELSE m.kind END AS kind,abs(m.amount_minor) AS amount_minor
        FROM platform.manual_payment_movements m
        UNION ALL
        SELECT m.workspace_id,m.business_id,NULL::uuid,m.id,
          CASE WHEN m.kind='PAYMENT' THEN m.provider_captured_at
            -- Bound the receipt deadline by the earliest possible execution, provided the
            -- same profile governed the entire request that confirmed the refund.
            WHEN NOT EXISTS(
              SELECT 1 FROM platform.fiscal_receipt_profiles v
              WHERE (v.workspace_id,v.business_id)=(m.workspace_id,m.business_id)
                AND v.effective_from>lower(m.refund_succeeded_during)
                AND v.effective_from<=upper(m.refund_succeeded_during)
            ) THEN lower(m.refund_succeeded_during) END,
          CASE m.kind WHEN 'PAYMENT' THEN 'PREPAYMENT' ELSE m.kind END,m.amount_minor
        FROM app.payment_movements m
        -- A confirmed RUB receipt can differ from the expected Hold amount.
        WHERE m.currency='RUB' AND m.test AND (m.kind='PAYMENT' OR m.reason IS NULL)
      ), pending AS (
        SELECT f.*,p.id AS profile_id,p.status AS profile_status,
          CASE f.kind WHEN 'PREPAYMENT' THEN p.prepayment_minutes WHEN 'REFUND' THEN p.refund_minutes
            WHEN 'CORRECTION' THEN p.correction_minutes END AS minutes
        FROM facts f LEFT JOIN LATERAL
          platform.fiscal_receipt_profile_at(f.workspace_id,f.business_id,f.occurred_at) p ON true
        WHERE NOT EXISTS(
          SELECT 1 FROM platform.fiscal_receipt_obligations r
          WHERE (r.workspace_id,r.business_id,r.kind)=(f.workspace_id,f.business_id,f.kind)
            AND (r.manual_movement_id=f.manual_id OR r.provider_movement_id=f.provider_id)
        )
      )
      INSERT INTO platform.fiscal_receipt_obligations(workspace_id,business_id,manual_movement_id,
        provider_movement_id,profile_version_id,kind,amount_minor,source_at,due_at,status,error_code)
      SELECT f.workspace_id,f.business_id,f.manual_id,f.provider_id,f.profile_id,
        f.kind,f.amount_minor,f.occurred_at,f.occurred_at+make_interval(mins=>f.minutes),
        CASE WHEN f.profile_status='ACTIVE' THEN 'REQUIRED' ELSE 'REVIEW' END,
        CASE WHEN f.occurred_at IS NULL THEN 'HISTORICAL_OPERATION_TIME_UNKNOWN'
          WHEN f.profile_id IS NULL THEN 'HISTORICAL_PROFILE_UNKNOWN'
          WHEN f.profile_status='SUSPENDED' THEN 'FISCAL_PROFILE_ERROR' END
      FROM pending f WHERE f.profile_id IS NULL OR f.minutes IS NOT NULL
      ORDER BY f.occurred_at,f.workspace_id,f.business_id,coalesce(f.manual_id,f.provider_id)
      LIMIT p_limit ON CONFLICT DO NOTHING;
      GET DIAGNOSTICS added=ROW_COUNT;
      RETURN added;
    END $$""",
}


FUNCTIONS = FUNCTIONS | {
    SCOPE: r"""CREATE FUNCTION platform.fiscal_receipt_scope(
      item platform.fiscal_receipt_obligations
    ) RETURNS jsonb LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
      WITH source AS (
        SELECT m.obligation_id,m.hold_id FROM platform.manual_payment_movements m
        WHERE (m.workspace_id,m.business_id,m.id)=(item.workspace_id,item.business_id,item.manual_movement_id)
        UNION ALL
        SELECT a.obligation_id,a.hold_id FROM app.payment_movements m JOIN app.payment_checkout_attempts a
          ON (a.workspace_id,a.business_id,a.id,a.shop_id)=(m.workspace_id,m.business_id,m.attempt_id,m.shop_id)
        WHERE (m.workspace_id,m.business_id,m.id)=(item.workspace_id,item.business_id,item.provider_movement_id)
      )
      SELECT jsonb_build_object('workspace_id',o.workspace_id,'business_id',o.business_id,
        'conversation_id',q.conversation_id,'request_id',q.request_id,'session_id',o.session_id,
        'client_id',q.client_id,'quote_id',o.quote_id,'order_id',o.order_id,'hold_id',h.id,'allocation_id',h.allocation_id)
      FROM source s JOIN app.payment_obligations o
        ON (o.workspace_id,o.business_id,o.id)=(item.workspace_id,item.business_id,s.obligation_id)
      JOIN app.quotes q ON (q.workspace_id,q.business_id,q.id)=(o.workspace_id,o.business_id,o.quote_id)
      JOIN app.reservation_holds h
        ON (h.workspace_id,h.business_id,h.session_id,h.id)=(o.workspace_id,o.business_id,o.session_id,s.hold_id)
    $$""",
    PUBLIC_ITEM: r"""CREATE FUNCTION platform.fiscal_receipt_public_item(
      item platform.fiscal_receipt_obligations
    ) RETURNS jsonb LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
      WITH parent AS (
        SELECT m.payment_id AS manual_id,NULL::uuid AS provider_id
        FROM platform.manual_payment_movements m
        WHERE item.kind IN ('REFUND','CORRECTION')
          AND (m.workspace_id,m.business_id,m.id)=(item.workspace_id,item.business_id,item.manual_movement_id)
        UNION ALL
        SELECT NULL::uuid,m.payment_movement_id FROM app.payment_movements m
        WHERE item.kind='REFUND'
          AND (m.workspace_id,m.business_id,m.id)=(item.workspace_id,item.business_id,item.provider_movement_id)
        UNION ALL
        SELECT item.manual_movement_id,item.provider_movement_id WHERE item.kind='OFFSET'
      )
      SELECT jsonb_build_object('id',item.id,'kind',item.kind,'status',item.status,'amount_minor',item.amount_minor,
        'currency','RUB','profile_version_id',item.profile_version_id,'responsible_id',p.responsible_id,
        'due_at',platform.quote_timestamp(item.due_at),
        'overdue',coalesce(item.due_at<statement_timestamp() AND
           (item.status IN ('REQUIRED','WAITING','FAILED','REVIEW')
            OR item.status='REGISTERED' AND p.requires_delivery),false),
        'requires_delivery',coalesce(p.requires_delivery,false),
        'source_movement_id',coalesce(item.manual_movement_id,item.provider_movement_id),
        'related_movement_id',(SELECT coalesce(s.manual_id,s.provider_id) FROM parent s),
        'related_receipt_id',(SELECT r.id FROM parent s JOIN platform.fiscal_receipt_obligations r
          ON (r.workspace_id,r.business_id,r.kind)=(item.workspace_id,item.business_id,'PREPAYMENT')
            AND (r.manual_movement_id=s.manual_id OR r.provider_movement_id=s.provider_id)),
        'registered_by',item.registered_by,'registered_at',platform.quote_timestamp(item.registered_at),
        'delivered_by',item.delivered_by,'delivered_at',platform.quote_timestamp(item.delivered_at),
        'error_code',item.error_code,
        'can_record_service',item.kind='PREPAYMENT' AND p.offset_minutes IS NOT NULL AND p.status='ACTIVE'
          AND NOT EXISTS(SELECT 1 FROM platform.fiscal_receipt_obligations r
            WHERE (r.workspace_id,r.business_id,r.kind)=(item.workspace_id,item.business_id,'OFFSET')
              AND (r.manual_movement_id=item.manual_movement_id OR r.provider_movement_id=item.provider_movement_id))
          AND EXISTS(SELECT 1 FROM platform.payment_activity_balance(item.workspace_id,item.business_id,
            coalesce(item.manual_movement_id,item.provider_movement_id),item.amount_minor,item.manual_movement_id IS NOT NULL)
            b WHERE b.available+b.reserved>0))
      FROM (SELECT item.workspace_id,item.business_id,item.profile_version_id) s
      LEFT JOIN platform.fiscal_receipt_profiles p
        ON (p.workspace_id,p.business_id,p.id)=(s.workspace_id,s.business_id,s.profile_version_id)
    $$""",
    OWNER_READ: r"""CREATE FUNCTION platform.fiscal_receipts_owner(
      p_selection jsonb,p_hold uuid
    ) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE business uuid:=(p_selection->>'business_id')::uuid;
      ws uuid:=platform.scheduling_owner_scope(business,'payment');
      client uuid:=(p_selection->>'client_id')::uuid; selection jsonb; items jsonb;
    BEGIN
      selection:=p_selection||jsonb_build_object('hold_id',p_hold,'allocation_id',
        platform.payment_obligation_scoped(ws,p_selection,p_hold,NULL,false)->'allocation_id');
      SELECT coalesce(jsonb_agg(platform.fiscal_receipt_public_item(r) ORDER BY r.source_at,r.id),'[]'::jsonb)
        INTO items FROM platform.fiscal_receipt_obligations r
      WHERE (r.workspace_id,r.business_id)=(ws,business) AND platform.fiscal_receipt_scope(r) @> selection;
      RETURN jsonb_build_object('items',items,'live_ready',false,
        'checkout_block_reason',platform.fiscal_post_gate(ws,business,client,'CHECKOUT'),
        'refund_block_reason',platform.fiscal_post_gate(ws,business,client,'REFUND'));
    END $$""",
    OWNER_TASKS: r"""CREATE FUNCTION platform.fiscal_receipt_tasks_owner(
      p_business uuid,p_cursor uuid
    ) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE ws uuid:=platform.scheduling_owner_scope(p_business,'payment');
    BEGIN
      RETURN (WITH selected AS (
        SELECT r FROM platform.fiscal_receipt_obligations r LEFT JOIN platform.fiscal_receipt_profiles p
          ON (p.workspace_id,p.business_id,p.id)=(r.workspace_id,r.business_id,r.profile_version_id)
        WHERE (r.workspace_id,r.business_id)=(ws,p_business) AND (p_cursor IS NULL OR r.id<p_cursor)
          AND (r.status IN ('REQUIRED','WAITING','FAILED','REVIEW') OR r.status='REGISTERED' AND p.requires_delivery)
        ORDER BY r.id DESC LIMIT 51
      ), page AS (
        SELECT s.r,(s.r).id AS id,platform.fiscal_receipt_scope(s.r) AS scope FROM selected s
        ORDER BY (s.r).id DESC LIMIT 50
      )
      SELECT jsonb_build_object(
        'items',coalesce(jsonb_agg(platform.fiscal_receipt_public_item(page.r)
          ||jsonb_build_object('scope',page.scope) ORDER BY page.id DESC),'[]'::jsonb),
        'next_cursor',CASE WHEN (SELECT count(*) FROM selected)>50
          THEN (SELECT page.id FROM page ORDER BY page.id LIMIT 1) END)
      FROM page WHERE page.scope IS NOT NULL);
    END $$""",
    OWNER_COMMAND: r"""CREATE FUNCTION platform.fiscal_receipt_owner_command(
      p_selection jsonb,p_hold uuid,p_receipt uuid,p_key text,p_action text,p jsonb
    ) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE business uuid:=(p_selection->>'business_id')::uuid;
      ws uuid:=platform.scheduling_owner_scope(business,'payment');
      actor uuid:=nullif(current_setting('asm.actor_id',true),'')::uuid;
      selection jsonb; body_hash text; digest text; previous_digest text; result uuid:=p_receipt;
      proof_kind text; proof_after timestamptz; moment timestamptz; remaining bigint;
      item platform.fiscal_receipt_obligations%ROWTYPE; saved platform.fiscal_receipt_commands%ROWTYPE;
      profile platform.fiscal_receipt_profiles%ROWTYPE;
    BEGIN
      IF current_database() NOT IN ('asm_local','asm_test') OR p_hold IS NULL OR p_receipt IS NULL
        OR p_key IS NULL OR p_key !~ '^[A-Za-z0-9._:-]{1,128}$'
        OR p_action IS NULL OR p_action NOT IN ('WAIT','FAIL','REGISTER','DELIVER','SERVICE_PERFORMED')
        OR jsonb_typeof(p) IS DISTINCT FROM 'object'
        THEN RAISE EXCEPTION 'INVALID_INPUT' USING ERRCODE='P3101'; END IF;
      IF p_action IN ('REGISTER','DELIVER') THEN
        IF p-'evidence_digest'<>'{}'::jsonb OR jsonb_typeof(p->'evidence_digest') IS DISTINCT FROM 'string'
          OR coalesce(p->>'evidence_digest','') !~ '^[0-9a-f]{64}$'
          THEN RAISE EXCEPTION 'INVALID_INPUT' USING ERRCODE='P3101'; END IF;
        digest:=p->>'evidence_digest';
      ELSIF p_action='FAIL' THEN
        IF p IS DISTINCT FROM '{"error_code":"TEST_PROCEDURE_FAILED"}'::jsonb
          THEN RAISE EXCEPTION 'INVALID_INPUT' USING ERRCODE='P3101'; END IF;
      ELSIF p<>'{}'::jsonb THEN
        RAISE EXCEPTION 'INVALID_INPUT' USING ERRCODE='P3101';
      END IF;

      body_hash:=platform.quote_hash(jsonb_build_array('fiscal_receipt_v1',p_selection,p_hold,p_receipt,p_action,p));
      PERFORM pg_advisory_xact_lock(hashtextextended(ws::text||':'||actor::text||':'||p_key,2043));
      selection:=p_selection||jsonb_build_object('hold_id',p_hold,'allocation_id',
        platform.payment_obligation_scoped(ws,p_selection,p_hold,NULL,false)->'allocation_id');
      SELECT r.* INTO item FROM platform.fiscal_receipt_obligations r
        WHERE (r.workspace_id,r.business_id,r.id)=(ws,business,p_receipt)
          AND platform.fiscal_receipt_scope(r) @> selection
        FOR UPDATE;
      IF NOT FOUND THEN RAISE EXCEPTION 'NOT_FOUND' USING ERRCODE='P3101'; END IF;
      SELECT c.* INTO saved FROM platform.fiscal_receipt_commands c
        WHERE (c.workspace_id,c.actor_id,c.command_key)=(ws,actor,p_key);
      IF FOUND THEN
        IF saved.command_hash IS DISTINCT FROM body_hash
          THEN RAISE EXCEPTION 'IDEMPOTENCY_KEY_CONFLICT' USING ERRCODE='P3101'; END IF;
        RETURN jsonb_build_object('id',saved.result_id);
      END IF;

      SELECT a.* INTO profile FROM platform.fiscal_receipt_profiles a
        WHERE (a.workspace_id,a.business_id,a.id)=(ws,business,item.profile_version_id);
      IF profile.status IS DISTINCT FROM 'ACTIVE'
        THEN RAISE EXCEPTION 'STALE_STATE' USING ERRCODE='P3101'; END IF;

      moment:=clock_timestamp();
      IF p_action='SERVICE_PERFORMED' THEN
        IF item.kind<>'PREPAYMENT' OR profile.offset_minutes IS NULL
          THEN RAISE EXCEPTION 'STALE_STATE' USING ERRCODE='P3101'; END IF;
        SELECT r.id INTO result FROM platform.fiscal_receipt_obligations r
          WHERE (r.workspace_id,r.business_id,r.kind)=(ws,business,'OFFSET')
            AND (r.manual_movement_id=item.manual_movement_id OR r.provider_movement_id=item.provider_movement_id);
        IF result IS NULL THEN
          -- Take the same source lock as corrections and refund decisions.
          IF item.manual_movement_id IS NOT NULL THEN
            PERFORM 1 FROM platform.manual_payment_movements m
              WHERE (m.workspace_id,m.business_id,m.id)=(ws,business,item.manual_movement_id) FOR UPDATE;
          ELSE
            PERFORM 1 FROM app.payment_movements m
              WHERE (m.workspace_id,m.business_id,m.id)=(ws,business,item.provider_movement_id) FOR UPDATE;
          END IF;
          SELECT b.available+b.reserved INTO remaining FROM platform.payment_activity_balance(
            ws,business,coalesce(item.manual_movement_id,item.provider_movement_id),item.amount_minor,
            item.manual_movement_id IS NOT NULL) b;
          IF remaining<=0 THEN RAISE EXCEPTION 'STALE_STATE' USING ERRCODE='P3101'; END IF;
          moment:=clock_timestamp();
          INSERT INTO platform.fiscal_receipt_obligations(workspace_id,business_id,manual_movement_id,
            provider_movement_id,profile_version_id,kind,amount_minor,source_at,due_at,status)
          VALUES(ws,business,item.manual_movement_id,item.provider_movement_id,profile.id,
            'OFFSET',remaining,moment,moment+make_interval(mins=>profile.offset_minutes),'REQUIRED')
          RETURNING id INTO result;
        END IF;
      ELSIF p_action IN ('REGISTER','DELIVER') THEN
        IF p_action='DELIVER' AND (NOT profile.requires_delivery OR item.registered_at IS NULL)
          THEN RAISE EXCEPTION 'STALE_STATE' USING ERRCODE='P3101'; END IF;
        proof_kind:=CASE p_action WHEN 'REGISTER' THEN 'REGISTRATION' ELSE 'DELIVERY' END;
        proof_after:=CASE p_action WHEN 'REGISTER' THEN item.source_at ELSE item.registered_at END;
        IF NOT EXISTS(SELECT 1 FROM platform.fiscal_receipt_evidence e
          WHERE (e.workspace_id,e.business_id,e.receipt_id,e.kind,e.evidence_digest)
            =(ws,business,p_receipt,proof_kind,digest) AND e.verified_at BETWEEN proof_after AND moment)
          THEN RAISE EXCEPTION 'EVIDENCE_MISMATCH' USING ERRCODE='P3101'; END IF;
        SELECT c.evidence_digest INTO previous_digest FROM platform.fiscal_receipt_commands c
          WHERE (c.workspace_id,c.business_id,c.receipt_id,c.action)=(ws,business,p_receipt,p_action)
          LIMIT 1;
        IF previous_digest IS NOT NULL THEN
          IF previous_digest<>digest THEN RAISE EXCEPTION 'STALE_STATE' USING ERRCODE='P3101'; END IF;
        ELSIF p_action='REGISTER' THEN
          UPDATE platform.fiscal_receipt_obligations r
            SET status='REGISTERED',registered_by=actor,registered_at=moment,error_code=NULL
            WHERE (r.workspace_id,r.business_id,r.id)=(ws,business,p_receipt);
        ELSE
          UPDATE platform.fiscal_receipt_obligations r
            SET status='DELIVERED',delivered_by=actor,delivered_at=moment,error_code=NULL
            WHERE (r.workspace_id,r.business_id,r.id)=(ws,business,p_receipt);
        END IF;
      ELSE
        IF item.status='DELIVERED' OR (item.registered_at IS NOT NULL AND NOT profile.requires_delivery)
          THEN RAISE EXCEPTION 'STALE_STATE' USING ERRCODE='P3101'; END IF;
        UPDATE platform.fiscal_receipt_obligations r
          SET status=CASE p_action WHEN 'WAIT' THEN 'WAITING' ELSE 'FAILED' END,error_code=p->>'error_code'
          WHERE (r.workspace_id,r.business_id,r.id)=(ws,business,p_receipt);
      END IF;

      INSERT INTO platform.fiscal_receipt_commands(workspace_id,business_id,receipt_id,actor_id,command_key,
        command_hash,action,evidence_digest,result_id,recorded_at)
      VALUES(ws,business,p_receipt,actor,p_key,body_hash,p_action,digest,result,moment);
      RETURN jsonb_build_object('id',result);
    END $$""",
}

RUNTIME = {PROJECT, OWNER_READ, OWNER_TASKS, OWNER_COMMAND}


def provider_admission(prior, checkout):
    before = {
        checkout.QUEUE: checkout.FUNCTIONS[checkout.QUEUE],
        checkout.PROVIDER_BEGIN: checkout.FUNCTIONS[checkout.PROVIDER_BEGIN],
        prior.COMMAND: prior.FUNCTIONS[prior.COMMAND],
        prior.REFUND_BEGIN: prior.FUNCTIONS[prior.REFUND_BEGIN],
    }
    queue = checkout.replace(
        before[checkout.QUEUE],
        "      kopecks:=(payment->'obligation'->>'amount_minor')::bigint;",
        """      IF platform.fiscal_post_gate(ws,business,c.client_id,'CHECKOUT') IS NOT NULL
        THEN RETURN NULL; END IF;
      kopecks:=(payment->'obligation'->>'amount_minor')::bigint;""",
    )
    begin = checkout.replace(
        before[checkout.PROVIDER_BEGIN],
        "      IF a.status='READY' THEN RETURN jsonb_build_object('action','SEND'); END IF;",
        """      -- Recheck after queueing. Known objects and reconciliation use GET.
      IF a.provider_id IS NULL AND a.status IN ('QUEUED','UNKNOWN')
        AND platform.fiscal_post_gate(a.workspace_id,a.business_id,a.client_id,'CHECKOUT') IS NOT NULL
      THEN
        PERFORM platform.messaging_reschedule(j.id,'DEPENDENCY_UNAVAILABLE',true); RETURN NULL;
      END IF;
      IF a.status='READY' THEN RETURN jsonb_build_object('action','SEND'); END IF;""",
    )
    command = checkout.replace(
        before[prior.COMMAND],
        "      available numeric; movement_kind text;",
        "      available numeric; movement_kind text; fiscal_block text;",
    )
    command = checkout.replace(
        command,
        """          SELECT b.available INTO available FROM platform.payment_activity_balance(
            ws,business,online.id,online.amount_minor,false) b;""",
        """          fiscal_block:=platform.fiscal_post_gate(
            ws,business,(p_selection->>'client_id')::uuid,'REFUND');
          IF fiscal_block IS NOT NULL THEN RAISE EXCEPTION '%',fiscal_block USING ERRCODE='P3101'; END IF;
          SELECT b.available INTO available FROM platform.payment_activity_balance(
            ws,business,online.id,online.amount_minor,false) b;""",
    )
    refund = checkout.replace(
        before[prior.REFUND_BEGIN],
        "      moment timestamptz; send_before timestamptz;",
        "      moment timestamptz; send_before timestamptz; fiscal_block text; client uuid;",
    )
    refund = checkout.replace(
        refund,
        "      IF d.first_request_at IS NULL THEN\n        rejected:=NOT authorized OR (verified AND (",
        """      SELECT a.client_id INTO STRICT client FROM app.payment_checkout_attempts a
        WHERE (a.workspace_id,a.business_id,a.id)=(m.workspace_id,m.business_id,m.attempt_id);
      fiscal_block:=platform.fiscal_post_gate(d.workspace_id,d.business_id,client,'REFUND');
      IF d.first_request_at IS NULL THEN
        rejected:=NOT authorized OR fiscal_block IS NOT NULL OR (verified AND (""",
    )
    refund = checkout.replace(
        refund,
        "      IF authorized AND verified AND NOT rejected AND correlations=0",
        "      IF authorized AND verified AND NOT rejected AND correlations=0 AND fiscal_block IS NULL",
    )
    refund = checkout.replace(
        refund,
        "ok:=platform.payment_refund_observe(m,observed);",
        "ok:=platform.payment_refund_observe(m,observed-'first_post_succeeded_at');",
    )
    return before, {
        signature: sql.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)
        for signature, sql in {
            checkout.QUEUE: queue,
            checkout.PROVIDER_BEGIN: begin,
            prior.COMMAND: command,
            prior.REFUND_BEGIN: refund,
        }.items()
    }


def dependencies():
    from pathlib import Path

    from alembic.script import ScriptDirectory

    scripts = op.get_context().script or ScriptDirectory(str(Path(__file__).resolve().parents[1]))
    prior = scripts.get_revision(down_revision).module
    paid, recon, checkout, profile, callers = prior.dependencies()
    _, changed = prior.changed_functions(paid, recon, checkout)
    profile, callers = prior.schema_sql(paid, profile, callers, prior.FUNCTIONS | changed)
    return prior, recon, checkout, profile, callers


def capture_reconciliation(prior, recon, checkout):
    before = prior.refund_reconciliation(recon, checkout)[recon.FINISH]
    finish = checkout.replace(
        before,
        "      next_status text:='REVIEW'; movement_credit boolean;",
        """      next_status text:='REVIEW'; movement_credit boolean;
      captured_at timestamptz; observed_at timestamptz;""",
    )
    finish = checkout.replace(
        finish,
        "      IF p_object IS NULL THEN RETURN platform.payment_reconciliation_retry(q,'GET_UNAVAILABLE'); END IF;",
        """      IF p_object IS NULL THEN RETURN platform.payment_reconciliation_retry(q,'GET_UNAVAILABLE'); END IF;
      IF q.kind='REFUND' AND jsonb_typeof(p_object)='object' THEN
        p_object:=p_object-'first_post_succeeded_at';
      END IF;""",
    )
    finish = checkout.replace(
        finish,
        """      ELSIF next_status='DONE' THEN
        INSERT INTO app.payment_movements(""",
        r"""      ELSIF next_status='DONE' THEN
        observed_at:=clock_timestamp();
        -- Time is optional evidence on the verified payment, independent of crediting it.
        IF q.kind='PAYMENT' AND p_object->>'captured_at'
          ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]{6})?[+]00:00$'
          AND pg_input_is_valid(p_object->>'captured_at','timestamptz') THEN
          captured_at:=(p_object->>'captured_at')::timestamptz;
          IF captured_at NOT BETWEEN a.first_request_at AND observed_at THEN captured_at:=NULL; END IF;
        END IF;
        INSERT INTO app.payment_movements(""",
    )
    finish = checkout.replace(
        finish,
        "amount_minor,currency,credited,reason,verified_at",
        "amount_minor,currency,credited,reason,verified_at,provider_captured_at",
    )
    finish = checkout.replace(
        finish,
        "amount,currency_code,movement_credit,problem,clock_timestamp()",
        "amount,currency_code,movement_credit,problem,observed_at,captured_at",
    )
    return before, finish.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)


def refund_timing(prior, checkout):
    before = prior.FUNCTIONS[prior.REFUND_OBSERVE]
    observed = checkout.replace(
        before,
        "      prior_refunds numeric; moment timestamptz:=clock_timestamp();",
        """      prior_refunds numeric; moment timestamptz:=clock_timestamp();
      succeeded_at timestamptz; succeeded_during tstzrange;""",
    )
    observed = checkout.replace(
        observed,
        "        IF prior_refunds+amount>original.amount_minor THEN RETURN false; END IF;",
        r"""        IF prior_refunds+amount>original.amount_minor THEN RETURN false; END IF;
        -- Only a successful reply under the original dispatch lease can bound execution.
        IF d.status='UNKNOWN' AND d.provider_id IS NULL AND d.first_dispatch_lease=d.lease_token
          AND p_object->>'first_post_succeeded_at'
            ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]{6})?[+]00:00$'
          AND pg_input_is_valid(p_object->>'first_post_succeeded_at','timestamptz') THEN
          succeeded_at:=(p_object->>'first_post_succeeded_at')::timestamptz;
          IF succeeded_at BETWEEN d.first_request_at AND moment THEN
            succeeded_during:=tstzrange(d.first_request_at,succeeded_at,'[]');
          END IF;
        END IF;""",
    )
    observed = checkout.replace(
        observed,
        "attempt_id,payment_movement_id,amount_minor,currency,credited,verified_at)",
        "attempt_id,payment_movement_id,amount_minor,currency,credited,verified_at,refund_succeeded_during)",
    )
    observed = checkout.replace(
        observed,
        "original.attempt_id,original.id,amount,original.currency,original.credited,moment)",
        "original.attempt_id,original.id,amount,original.currency,original.credited,moment,succeeded_during)",
    )
    return before, observed.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)


def schema_sql(prior, profile, callers, definitions):
    new_callers = {
        name: sql.replace(prior.PROFILE, PROFILE).replace("'0042'", "'0043'")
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

    columns = []
    for table, sql in TABLES.items():
        names = re.findall(
            r"^      ([a-z_0-9]+) (?:uuid|text|integer|bigint|boolean|timestamptz)\b", sql, re.M
        )
        columns.append(f"('{table}',ARRAY[{','.join(repr(name) for name in names)}]::text[])")
    profile = prior.append_columns(
        profile, PROVIDER_MOVEMENTS, "provider_captured_at", "refund_succeeded_during"
    )
    new_tables = 109 + len(TABLES)
    profile = (
        profile.replace(prior.PROFILE, PROFILE)
        .replace(" AS (VALUES ", " AS (VALUES " + ",\n".join(additions) + ",\n", 1)
        .replace(
            "columns_expected(table_name,column_names) AS (VALUES ",
            "columns_expected(table_name,column_names) AS (VALUES " + ",\n".join(columns) + ",\n",
            1,
        )
        .replace("FROM functions)=499", f"FROM functions)={499 + extra}")
        .replace("FROM expected)=498", f"FROM expected)={498 + extra}")
        .replace("FROM tables)=109", f"FROM tables)={new_tables}")
        .replace("FROM columns_expected)=109", f"FROM columns_expected)={new_tables}")
        .replace(
            "FROM tables WHERE name IN (",
            "FROM tables WHERE name IN (" + ",".join(repr(table) for table in TABLES) + ",",
            1,
        )
        .replace("'0042'", "'0043'")
        .replace(prior.NONFUNCTION, NONFUNCTION)
    )
    return profile, new_callers


def upgrade():
    prior, recon, checkout, profile, callers = dependencies()
    _, changed = provider_admission(prior, checkout)
    _, changed[recon.FINISH] = capture_reconciliation(prior, recon, checkout)
    _, changed[prior.REFUND_OBSERVE] = refund_timing(prior, checkout)
    op.execute(f"""ALTER TABLE {PROVIDER_MOVEMENTS} ADD COLUMN provider_captured_at timestamptz
      CHECK(provider_captured_at IS NULL OR (
        kind='PAYMENT' AND isfinite(provider_captured_at) AND provider_captured_at<=verified_at)),
      ADD COLUMN refund_succeeded_during tstzrange
      CHECK(refund_succeeded_during IS NULL OR (
        kind='REFUND' AND lower_inc(refund_succeeded_during) AND upper_inc(refund_succeeded_during)
        AND isfinite(lower(refund_succeeded_during)) AND upper(refund_succeeded_during)<=verified_at))""")
    for table, sql in TABLES.items():
        op.execute(sql)
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY fiscal_receipt_migrator ON {table} TO asm_migrator USING(true) WITH CHECK(true)"
        )
        op.execute(f"REVOKE ALL ON {table} FROM PUBLIC,asm_runtime")
    for sql in INDEXES:
        op.execute(sql)
    for signature, sql in FUNCTIONS.items():
        op.execute(sql)
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC,asm_runtime")
        if signature in RUNTIME:
            op.execute(f"GRANT EXECUTE ON FUNCTION {signature} TO asm_runtime")
    for sql in changed.values():
        op.execute(sql)
    new_profile, new_callers = schema_sql(prior, profile, callers, FUNCTIONS | changed)
    for sql in new_callers.values():
        op.execute(sql)
    op.execute(new_profile)
    op.execute(f"REVOKE ALL ON FUNCTION {PROFILE} FROM PUBLIC,asm_runtime")


def downgrade():
    prior, recon, checkout, _, callers = dependencies()
    before, _ = provider_admission(prior, checkout)
    before[recon.FINISH], _ = capture_reconciliation(prior, recon, checkout)
    before[prior.REFUND_OBSERVE], _ = refund_timing(prior, checkout)
    op.execute(
        "LOCK TABLE " + ",".join((*TABLES, PROVIDER_MOVEMENTS)) + " IN ACCESS EXCLUSIVE MODE"
    )
    durable = " OR ".join(f"EXISTS(SELECT 1 FROM {table})" for table in TABLES)
    durable += f""" OR EXISTS(SELECT 1 FROM {PROVIDER_MOVEMENTS}
      WHERE provider_captured_at IS NOT NULL OR refund_succeeded_during IS NOT NULL)"""
    op.execute(f"""DO $$ BEGIN
      IF {durable} THEN RAISE EXCEPTION 'FISCAL_RECEIPT_DURABLE_DATA' USING ERRCODE='55000'; END IF;
    END $$""")
    for sql in callers.values():
        op.execute(sql)
    op.execute(f"DROP FUNCTION {PROFILE}")
    for sql in before.values():
        op.execute(sql.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1))
    for signature in reversed(FUNCTIONS):
        op.execute(f"DROP FUNCTION {signature}")
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE {table}")
    op.execute(
        f"ALTER TABLE {PROVIDER_MOVEMENTS} DROP COLUMN provider_captured_at, DROP COLUMN refund_succeeded_during"
    )
