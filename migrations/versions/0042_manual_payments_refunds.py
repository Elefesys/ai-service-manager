"""Record owner-confirmed money and reserve owner-approved refunds."""

import hashlib
import re

from alembic import op

revision = "0042"
down_revision = "0041"
branch_labels = None
depends_on = None

PROFILE = "platform.manual_payments_refunds_schema_profile()"
NONFUNCTION = "c2639b42baa3972c241788a81ff2d50202c806d718dcc5b28203061bb33c5005"
MANUAL = "platform.manual_payment_movements"
REFUNDS = "platform.payment_refund_intents"
RESULTS = "platform.paid_hold_results"
INBOX = "platform.payment_reconciliation_inbox"
TOTALS = "platform.payment_activity_totals(uuid,uuid,uuid,uuid)"
BALANCE = "platform.payment_activity_balance(uuid,uuid,uuid,bigint,boolean)"
UNCERTAIN = "platform.payment_online_uncertain(uuid,uuid,uuid)"
COMMAND = "platform.payment_owner_command(jsonb,uuid,text,text,jsonb)"
ACTIVITY = "platform.payment_activity_owner(jsonb,uuid)"
ELIGIBILITY = "platform.scheduling_paid_hold_problem(app.payment_obligations,app.reservation_holds,app.availability_options,uuid,timestamptz)"
REFUND_OBSERVE = "platform.payment_refund_observe(app.payment_movements,jsonb)"
REFUND_CLAIM = "platform.payment_refund_claim(jsonb)"
REFUND_BEGIN = "platform.payment_refund_begin(uuid,uuid,jsonb,jsonb)"
REFUND_FINISH = "platform.payment_refund_finish(uuid,uuid,jsonb)"

TABLES = {
    MANUAL: r"""CREATE TABLE platform.manual_payment_movements (
      workspace_id uuid NOT NULL,
      business_id uuid NOT NULL,
      id uuid NOT NULL DEFAULT uuidv7(),
      obligation_id uuid NOT NULL,
      hold_id uuid NOT NULL,
      payment_id uuid,
      actor_id uuid NOT NULL,
      kind text NOT NULL CHECK(kind IN ('PAYMENT','CORRECTION','REFUND')),
      method text NOT NULL CHECK(method IN ('CASH','TRANSFER')),
      amount_minor bigint NOT NULL CHECK(abs(amount_minor) BETWEEN 1 AND 100000000000),
      reason text NOT NULL CHECK(reason=btrim(reason) AND length(reason) BETWEEN 1 AND 300),
      recorded_at timestamptz NOT NULL CHECK(isfinite(recorded_at)),
      control_generation bigint NOT NULL CHECK(control_generation>0),
      command_key text NOT NULL CHECK(command_key ~ '^[A-Za-z0-9._:-]{1,128}$'),
      command_hash text NOT NULL CHECK(command_hash ~ '^[0-9a-f]{64}$'),
      PRIMARY KEY(workspace_id,business_id,id),
      UNIQUE(workspace_id,business_id,hold_id,obligation_id,id),
      UNIQUE(workspace_id,actor_id,command_key),
      FOREIGN KEY(workspace_id,business_id,obligation_id)
        REFERENCES app.payment_obligations(workspace_id,business_id,id),
      FOREIGN KEY(workspace_id,business_id,hold_id)
        REFERENCES app.reservation_holds(workspace_id,business_id,id),
      FOREIGN KEY(workspace_id,business_id,hold_id,obligation_id,payment_id)
        REFERENCES platform.manual_payment_movements(workspace_id,business_id,hold_id,obligation_id,id),
      FOREIGN KEY(workspace_id,actor_id)
        REFERENCES platform.workspace_memberships(workspace_id,user_account_id),
      CHECK((kind='PAYMENT')=(payment_id IS NULL)),
      CHECK((kind='CORRECTION')=(amount_minor<0))
    )""",
    REFUNDS: r"""CREATE TABLE platform.payment_refund_intents (
      workspace_id uuid NOT NULL,
      business_id uuid NOT NULL,
      id uuid PRIMARY KEY DEFAULT uuidv7(),
      payment_movement_id uuid NOT NULL,
      actor_id uuid NOT NULL,
      shop_id text NOT NULL,
      amount_minor bigint NOT NULL CHECK(amount_minor BETWEEN 1 AND 100000000000),
      reason text NOT NULL CHECK(reason=btrim(reason) AND length(reason) BETWEEN 1 AND 300),
      command_key text NOT NULL CHECK(command_key ~ '^[A-Za-z0-9._:-]{1,128}$'),
      command_hash text NOT NULL CHECK(command_hash ~ '^[0-9a-f]{64}$'),
      recorded_at timestamptz NOT NULL CHECK(isfinite(recorded_at)),
      status text NOT NULL DEFAULT 'PENDING' CHECK(status IN ('PENDING','UNKNOWN','SUCCEEDED','REJECTED')),
      provider_id text CHECK(provider_id ~ '^[a-zA-Z0-9_-]{1,64}$'),
      idempotence_key uuid NOT NULL DEFAULT gen_random_uuid() UNIQUE,
      request_body text NOT NULL CHECK(length(request_body) BETWEEN 1 AND 1024),
      request_sha256 text NOT NULL CHECK(request_sha256=encode(sha256(convert_to(request_body,'UTF8')),'hex')),
      first_request_at timestamptz CHECK(isfinite(first_request_at) AND first_request_at>=recorded_at),
      first_dispatch_lease uuid,
      available_at timestamptz NOT NULL CHECK(isfinite(available_at)),
      lease_token uuid,
      lease_until timestamptz CHECK(isfinite(lease_until)),
      attempts integer NOT NULL DEFAULT 0 CHECK(attempts>=0),
      UNIQUE(workspace_id,actor_id,command_key),
      UNIQUE(shop_id,provider_id),
      FOREIGN KEY(workspace_id,business_id,payment_movement_id)
        REFERENCES app.payment_movements(workspace_id,business_id,id),
      FOREIGN KEY(workspace_id,business_id,shop_id)
        REFERENCES platform.payment_checkout_test_shops(workspace_id,business_id,shop_id),
      FOREIGN KEY(workspace_id,actor_id)
        REFERENCES platform.workspace_memberships(workspace_id,user_account_id),
      CHECK((lease_token IS NULL)=(lease_until IS NULL)),
      CHECK((first_dispatch_lease IS NULL)=(first_request_at IS NULL)),
      CHECK(lease_token IS NULL OR status IN ('PENDING','UNKNOWN')),
      CHECK(provider_id IS NULL OR first_request_at IS NOT NULL),
      CHECK(status NOT IN ('UNKNOWN','SUCCEEDED') OR first_request_at IS NOT NULL),
      CHECK(status<>'SUCCEEDED' OR provider_id IS NOT NULL)
    )""",
}

INDEXES = (
    """CREATE INDEX manual_payment_movements_parent
      ON platform.manual_payment_movements(workspace_id,business_id,payment_id) WHERE payment_id IS NOT NULL""",
    """CREATE INDEX payment_refund_intents_parent
      ON platform.payment_refund_intents(workspace_id,business_id,payment_movement_id)""",
    """CREATE INDEX payment_refund_intents_due
      ON platform.payment_refund_intents(shop_id,available_at,id) WHERE status IN ('PENDING','UNKNOWN')""",
    """CREATE INDEX payment_reconciliation_refund_balance
      ON platform.payment_reconciliation_inbox(workspace_id,business_id,refund_payment_movement_id)
      WHERE refund_payment_movement_id IS NOT NULL AND status IN ('READY','LEASED')""",
)

FUNCTIONS = {
    TOTALS: r"""CREATE FUNCTION platform.payment_activity_totals(
      ws uuid,business uuid,obligation uuid,p_hold uuid
    ) RETURNS TABLE(received numeric,refunded numeric,credited numeric)
    LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
      SELECT coalesce(sum(x.amount) FILTER(WHERE x.kind IN ('PAYMENT','CORRECTION')),0),
        coalesce(sum(x.amount) FILTER(WHERE x.kind='REFUND'),0),
        greatest(coalesce(sum(
          CASE WHEN x.kind='REFUND' THEN -x.amount ELSE x.amount END
        ) FILTER(WHERE x.credit),0),0)
      FROM (
        SELECT m.kind,m.amount_minor AS amount,m.credited AS credit
        FROM app.payment_checkout_attempts a JOIN app.payment_movements m
          ON (m.workspace_id,m.business_id,m.attempt_id,m.shop_id)=(a.workspace_id,a.business_id,a.id,a.shop_id)
        WHERE (a.workspace_id,a.business_id,a.obligation_id)=(ws,business,obligation)
          AND (p_hold IS NULL OR a.hold_id=p_hold) AND m.currency='RUB'
          AND (m.kind='PAYMENT' OR m.reason IS NULL)
        UNION ALL
        SELECT m.kind,m.amount_minor,true FROM platform.manual_payment_movements m
        WHERE (m.workspace_id,m.business_id,m.obligation_id)=(ws,business,obligation)
          AND (p_hold IS NULL OR m.hold_id=p_hold)
      ) x
    $$""",
    BALANCE: r"""CREATE FUNCTION platform.payment_activity_balance(
      ws uuid,business uuid,p_id uuid,p_amount bigint,p_manual boolean
    ) RETURNS TABLE(refunded numeric,reserved numeric,available numeric)
    LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
      WITH totals AS (
        SELECT
          CASE WHEN p_manual THEN coalesce((
            SELECT sum(m.amount_minor) FROM platform.manual_payment_movements m
            WHERE (m.workspace_id,m.business_id,m.payment_id,m.kind)=(ws,business,p_id,'REFUND')
          ),0) ELSE coalesce((
            SELECT sum(m.amount_minor) FROM app.payment_movements m
            WHERE (m.workspace_id,m.business_id,m.payment_movement_id,m.kind,m.currency)
              =(ws,business,p_id,'REFUND','RUB') AND m.reason IS NULL
          ),0) END AS refunded,
          CASE WHEN p_manual THEN 0 ELSE coalesce((
            SELECT sum(held.amount_minor) FROM (
              SELECT r.amount_minor FROM platform.payment_refund_intents r
              WHERE (r.workspace_id,r.business_id,r.payment_movement_id)=(ws,business,p_id)
                AND r.status IN ('PENDING','UNKNOWN')
                AND NOT EXISTS(
                  SELECT 1 FROM app.payment_movements m
                  WHERE (m.workspace_id,m.business_id,m.payment_movement_id,m.provider_id,m.kind)
                    =(r.workspace_id,r.business_id,r.payment_movement_id,r.provider_id,'REFUND')
                    AND m.reason IS NULL
                )
              UNION ALL
              SELECT q.observed_amount_minor FROM platform.payment_reconciliation_inbox q
              WHERE (q.workspace_id,q.business_id,q.refund_payment_movement_id)=(ws,business,p_id)
                AND q.status IN ('READY','LEASED')
                AND NOT EXISTS(
                  SELECT 1 FROM app.payment_movements m
                  WHERE (m.workspace_id,m.business_id,m.shop_id,m.payment_movement_id,m.provider_id,m.kind)
                    =(q.workspace_id,q.business_id,q.shop_id,q.refund_payment_movement_id,q.object_id,'REFUND')
                    AND m.reason IS NULL
                )
                AND NOT EXISTS(
                  SELECT 1 FROM platform.payment_refund_intents r
                  WHERE (r.workspace_id,r.business_id,r.shop_id,r.payment_movement_id,r.provider_id)
                    =(q.workspace_id,q.business_id,q.shop_id,q.refund_payment_movement_id,q.object_id)
                    AND r.status IN ('PENDING','UNKNOWN')
                )
            ) held
          ),0) END AS reserved,
          CASE WHEN p_manual THEN coalesce((
            SELECT sum(m.amount_minor) FROM platform.manual_payment_movements m
            WHERE (m.workspace_id,m.business_id,m.payment_id,m.kind)=(ws,business,p_id,'CORRECTION')
          ),0) ELSE 0 END AS correction
      )
      SELECT refunded,reserved,p_amount+correction-refunded-reserved FROM totals
    $$""",
    UNCERTAIN: r"""CREATE FUNCTION platform.payment_online_uncertain(
      ws uuid,business uuid,obligation uuid
    ) RETURNS boolean LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
      SELECT EXISTS (
        SELECT 1 FROM app.payment_checkout_attempts a
        WHERE (a.workspace_id,a.business_id,a.obligation_id)=(ws,business,obligation)
          AND a.status NOT IN ('CANCELED','BLOCKED')
          AND NOT EXISTS (
            SELECT 1 FROM app.payment_movements m
            WHERE (m.workspace_id,m.business_id,m.attempt_id,m.kind,m.provider_id)
              =(a.workspace_id,a.business_id,a.id,'PAYMENT',a.provider_id)
          )
          AND NOT EXISTS (
            SELECT 1 FROM platform.payment_reconciliation_inbox q
            WHERE (q.workspace_id,q.business_id,q.shop_id,q.kind,q.object_id,q.status)
              =(a.workspace_id,a.business_id,a.shop_id,'PAYMENT',a.provider_id,'IGNORED')
          )
      )
    $$""",
    COMMAND: r"""CREATE FUNCTION platform.payment_owner_command(
      p_selection jsonb,p_hold uuid,p_key text,p_op text,p jsonb
    ) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE business uuid:=(p_selection->>'business_id')::uuid;
      ws uuid:=platform.scheduling_owner_scope(business,'payment');
      actor uuid:=nullif(current_setting('asm.actor_id',true),'')::uuid;
      payment jsonb; aid uuid:=uuidv7(); command_hash text; saved_hash text; saved_id uuid;
      o app.payment_obligations%ROWTYPE; c app.conversations%ROWTYPE;
      offline platform.manual_payment_movements%ROWTYPE; online app.payment_movements%ROWTYPE;
      method text; amount bigint; note text; source_id uuid; body text; moment timestamptz;
      available numeric; movement_kind text;
    BEGIN
      IF current_database() NOT IN ('asm_local','asm_test')
        OR p_key IS NULL OR p_key !~ '^[A-Za-z0-9._:-]{1,128}$'
        OR p_op IS NULL OR p_op NOT IN ('RECEIPT','CORRECTION','REFUND')
        OR jsonb_typeof(p) IS DISTINCT FROM 'object'
        OR jsonb_typeof(p->'amount_minor') IS DISTINCT FROM 'number'
        OR coalesce(p->>'amount_minor','') !~ '^[1-9][0-9]{0,11}$'
        OR (p->>'amount_minor')::bigint>100000000000
        OR jsonb_typeof(p->'reason') IS DISTINCT FROM 'string'
        OR p->>'reason' IS DISTINCT FROM btrim(p->>'reason')
        OR p->>'reason' !~ '[^[:space:]]'
        OR length(p->>'reason') NOT BETWEEN 1 AND 300
        THEN RAISE EXCEPTION 'INVALID_INPUT' USING ERRCODE='P3101'; END IF;
      IF p_op='RECEIPT' THEN
        IF p-ARRAY['method','amount_minor','reason','acknowledge_online_risk']<>'{}'::jsonb
          OR coalesce(p->>'method','') NOT IN ('CASH','TRANSFER')
          OR jsonb_typeof(p->'acknowledge_online_risk') IS DISTINCT FROM 'boolean'
          THEN RAISE EXCEPTION 'INVALID_INPUT' USING ERRCODE='P3101'; END IF;
        method:=p->>'method';
        movement_kind:='PAYMENT';
      ELSE
        IF p-ARRAY['payment_id','amount_minor','reason','confirm_offline']<>'{}'::jsonb
          OR coalesce(p->>'payment_id','') !~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
          OR (p_op='CORRECTION' AND p ? 'confirm_offline')
          OR (p_op='REFUND' AND jsonb_typeof(p->'confirm_offline') IS DISTINCT FROM 'boolean')
          THEN RAISE EXCEPTION 'INVALID_INPUT' USING ERRCODE='P3101'; END IF;
        source_id:=(p->>'payment_id')::uuid;
        movement_kind:=p_op;
      END IF;

      amount:=(p->>'amount_minor')::bigint;
      note:=p->>'reason';
      command_hash:=platform.quote_hash(jsonb_build_array('payment_owner_v1',p_selection,p_hold,p_op,p));
      PERFORM pg_advisory_xact_lock(hashtextextended(ws::text||':'||actor::text||':'||p_key,2042));
      SELECT r.id,r.command_hash INTO saved_id,saved_hash FROM (
        SELECT m.id,m.command_hash FROM platform.manual_payment_movements m
          WHERE (m.workspace_id,m.actor_id,m.command_key)=(ws,actor,p_key)
        UNION ALL
        SELECT d.id,d.command_hash FROM platform.payment_refund_intents d
          WHERE (d.workspace_id,d.actor_id,d.command_key)=(ws,actor,p_key)
      ) r;
      IF FOUND THEN
        IF saved_hash IS DISTINCT FROM command_hash
          THEN RAISE EXCEPTION 'IDEMPOTENCY_KEY_CONFLICT' USING ERRCODE='P3101'; END IF;
        RETURN jsonb_build_object('id',saved_id);
      END IF;

      -- The receipt uses the same conversation -> resource -> obligation order
      -- as checkout and calendar application.
      IF p_op='RECEIPT' THEN
        SELECT * INTO c FROM app.conversations
        WHERE (workspace_id,business_id,id,client_id)=(ws,business,
          (p_selection->>'conversation_id')::uuid,(p_selection->>'client_id')::uuid)
        FOR NO KEY UPDATE;
        IF NOT FOUND THEN RAISE EXCEPTION 'NOT_FOUND' USING ERRCODE='P3101'; END IF;
      END IF;
      payment:=platform.payment_obligation_scoped(ws,p_selection,p_hold,NULL,
        CASE WHEN p_op='RECEIPT' THEN NULL ELSE false END);
      IF (payment->'obligation'->>'id') IS NULL
        THEN RAISE EXCEPTION 'STALE_STATE' USING ERRCODE='P3101'; END IF;
      SELECT * INTO STRICT o FROM app.payment_obligations
        WHERE (workspace_id,business_id,id)=(ws,business,(payment->'obligation'->>'id')::uuid);

      IF p_op='RECEIPT' THEN
        PERFORM 1 FROM app.payment_obligations WHERE (workspace_id,business_id,id)=(ws,business,o.id)
          FOR NO KEY UPDATE;
        IF p->'acknowledge_online_risk'='false'::jsonb AND platform.payment_online_uncertain(ws,business,o.id)
          THEN RAISE EXCEPTION 'ONLINE_PAYMENT_UNCERTAIN' USING ERRCODE='P3101'; END IF;
      ELSE
        SELECT * INTO offline FROM platform.manual_payment_movements
          WHERE (workspace_id,business_id,id,hold_id,obligation_id,kind)
            =(ws,business,source_id,p_hold,o.id,'PAYMENT')
          FOR UPDATE;
        IF FOUND THEN
          PERFORM 1 FROM app.payment_obligations WHERE (workspace_id,business_id,id)=(ws,business,o.id)
            FOR NO KEY UPDATE;
          IF p_op='REFUND' AND p->'confirm_offline'='false'::jsonb
            THEN RAISE EXCEPTION 'REFUND_CONFIRMATION_REQUIRED' USING ERRCODE='P3101'; END IF;
          SELECT b.available INTO available FROM platform.payment_activity_balance(
            ws,business,offline.id,offline.amount_minor,true) b;
          IF amount>available THEN RAISE EXCEPTION 'REFUND_BALANCE_INSUFFICIENT' USING ERRCODE='P3101'; END IF;
          method:=offline.method;
          c.control_generation:=offline.control_generation;
        ELSIF p_op='REFUND' AND current_database()='asm_test' THEN
          SELECT m.* INTO online FROM app.payment_movements m JOIN app.payment_checkout_attempts a
            ON (a.workspace_id,a.business_id,a.id,a.shop_id)=(m.workspace_id,m.business_id,m.attempt_id,m.shop_id)
          WHERE (m.workspace_id,m.business_id,m.id,m.kind,m.currency,m.provider,m.test,
                 a.hold_id,a.obligation_id)
            =(ws,business,source_id,'PAYMENT','RUB','YOOKASSA',true,p_hold,o.id)
          FOR UPDATE OF m;
          IF NOT FOUND THEN RAISE EXCEPTION 'NOT_FOUND' USING ERRCODE='P3101'; END IF;
          IF p->'confirm_offline'='true'::jsonb
            THEN RAISE EXCEPTION 'INVALID_INPUT' USING ERRCODE='P3101'; END IF;
          SELECT b.available INTO available FROM platform.payment_activity_balance(
            ws,business,online.id,online.amount_minor,false) b;
          IF amount>available THEN RAISE EXCEPTION 'REFUND_BALANCE_INSUFFICIENT' USING ERRCODE='P3101'; END IF;
          IF amount<100 OR (available-amount BETWEEN 1 AND 99)
            THEN RAISE EXCEPTION 'INVALID_INPUT' USING ERRCODE='P3101'; END IF;

          moment:=clock_timestamp();
          body:=jsonb_build_object('payment_id',online.provider_id,
            'amount',jsonb_build_object('value',(amount/100)::text||'.'||lpad((amount%100)::text,2,'0'),'currency','RUB'),
            'metadata',jsonb_build_object('asm_refund_id',aid))::text;
          INSERT INTO platform.payment_refund_intents(workspace_id,business_id,id,payment_movement_id,
            actor_id,shop_id,amount_minor,reason,command_key,command_hash,recorded_at,request_body,
            request_sha256,available_at)
          VALUES(ws,business,aid,online.id,actor,online.shop_id,amount,note,p_key,command_hash,moment,
            body,encode(sha256(convert_to(body,'UTF8')),'hex'),moment);
          RETURN jsonb_build_object('id',aid);
        ELSE
          RAISE EXCEPTION 'NOT_FOUND' USING ERRCODE='P3101';
        END IF;
      END IF;

      moment:=clock_timestamp();
      INSERT INTO platform.manual_payment_movements(workspace_id,business_id,id,obligation_id,hold_id,
        payment_id,actor_id,kind,method,amount_minor,reason,recorded_at,control_generation,command_key,command_hash)
      VALUES(ws,business,aid,o.id,p_hold,source_id,actor,movement_kind,method,
        CASE WHEN p_op='CORRECTION' THEN -amount ELSE amount END,note,moment,c.control_generation,p_key,command_hash);
      IF p_op='RECEIPT' AND EXISTS (
        SELECT 1 FROM platform.payment_activity_totals(ws,business,o.id,p_hold) t
        WHERE t.credited>=o.amount_minor
      ) AND NOT EXISTS (
        SELECT 1 FROM platform.paid_hold_results r
        WHERE (r.workspace_id,r.business_id,r.hold_id)=(ws,business,p_hold)
      ) THEN
        INSERT INTO platform.messaging_jobs(workspace_id,id,connection_id,kind,correlation_id)
          VALUES(ws,aid,c.connection_id,'APPLY_PAID_HOLD',aid);
      END IF;
      RETURN jsonb_build_object('id',aid);
    END $$""",
    ACTIVITY: r"""CREATE FUNCTION platform.payment_activity_owner(
      p_selection jsonb,p_hold uuid
    ) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE business uuid:=(p_selection->>'business_id')::uuid;
      ws uuid:=platform.scheduling_owner_scope(business,'payment');
      obligation uuid;
    BEGIN
      obligation:=(platform.payment_obligation_scoped(
        ws,p_selection,p_hold,NULL,false)->'obligation'->>'id')::uuid;
      RETURN (
        WITH manual AS (
          SELECT m.id,m.kind,'MANUAL'::text AS source,m.method,m.amount_minor,m.actor_id,m.recorded_at,
            m.reason,m.payment_id,'RECORDED'::text AS status,
            balance.refunded AS refunded_minor,balance.reserved AS reserved_minor,
            greatest(balance.available,0) AS available_minor
          FROM platform.manual_payment_movements m
          LEFT JOIN LATERAL platform.payment_activity_balance(
            ws,business,m.id,m.amount_minor,true) balance ON m.kind='PAYMENT'
          WHERE (m.workspace_id,m.business_id,m.obligation_id,m.hold_id)
            =(ws,business,obligation,p_hold)
        ), online AS (
          SELECT m.id,m.kind,'YOOKASSA'::text AS source,NULL::text AS method,m.amount_minor,
            NULL::uuid AS actor_id,m.verified_at AS recorded_at,m.reason,m.payment_movement_id AS payment_id,
            'RECORDED'::text AS status,balance.refunded AS refunded_minor,balance.reserved AS reserved_minor,
            greatest(balance.available,0) AS available_minor
          FROM app.payment_checkout_attempts a JOIN app.payment_movements m
            ON (m.workspace_id,m.business_id,m.attempt_id)=(a.workspace_id,a.business_id,a.id)
          LEFT JOIN LATERAL platform.payment_activity_balance(
            ws,business,m.id,m.amount_minor,false) balance ON m.kind='PAYMENT' AND m.currency='RUB'
          WHERE (a.workspace_id,a.business_id,a.obligation_id,a.hold_id)=(ws,business,obligation,p_hold)
            AND m.currency='RUB' AND (m.kind='PAYMENT' OR m.reason IS NULL)
            AND NOT EXISTS (
              SELECT 1 FROM platform.payment_refund_intents d
              WHERE (d.workspace_id,d.business_id,d.shop_id,d.payment_movement_id,d.provider_id,d.status)
                =(m.workspace_id,m.business_id,m.shop_id,m.payment_movement_id,m.provider_id,'SUCCEEDED')
            )
        ), refunds AS (
          SELECT d.id,'REFUND'::text AS kind,'YOOKASSA'::text AS source,NULL::text AS method,
            d.amount_minor,d.actor_id,d.recorded_at,d.reason,d.payment_movement_id AS payment_id,d.status,
            NULL::numeric AS refunded_minor,NULL::numeric AS reserved_minor,NULL::numeric AS available_minor
          FROM platform.payment_refund_intents d JOIN app.payment_movements m
            ON (m.workspace_id,m.business_id,m.id)=(d.workspace_id,d.business_id,d.payment_movement_id)
          JOIN app.payment_checkout_attempts a
            ON (a.workspace_id,a.business_id,a.id)=(m.workspace_id,m.business_id,m.attempt_id)
          WHERE (a.workspace_id,a.business_id,a.obligation_id,a.hold_id)=(ws,business,obligation,p_hold)
        )
        SELECT jsonb_build_object('online_payment_uncertain',platform.payment_online_uncertain(ws,business,obligation),
          'entries',coalesce(jsonb_agg(
            to_jsonb(e)||jsonb_build_object('recorded_at',platform.quote_timestamp(e.recorded_at),
              'available_minor',CASE WHEN e.kind='PAYMENT' THEN least(e.available_minor,9007199254740991) END,
              'reserved_minor',CASE WHEN e.kind='PAYMENT' THEN least(e.reserved_minor,9007199254740991) END,
              'refunded_minor',CASE WHEN e.kind='PAYMENT' THEN least(e.refunded_minor,9007199254740991) END)
            ORDER BY e.recorded_at,e.id),'[]'::jsonb))
        FROM (SELECT * FROM manual UNION ALL SELECT * FROM online UNION ALL SELECT * FROM refunds) e
      );
    END $$""",
}

FUNCTIONS = FUNCTIONS | {
    REFUND_OBSERVE: r"""CREATE FUNCTION platform.payment_refund_observe(
      original app.payment_movements,p_object jsonb
    ) RETURNS boolean LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
    DECLARE d platform.payment_refund_intents%ROWTYPE;
      known platform.payment_reconciliation_inbox%ROWTYPE; recorded app.payment_movements%ROWTYPE;
      external_id text; amount bigint; provider_status text; next_status text;
      prior_refunds numeric; moment timestamptz:=clock_timestamp();
    BEGIN
      external_id:=p_object->>'id';
      provider_status:=p_object->>'status';
      IF external_id IS NULL OR external_id !~ '^[a-zA-Z0-9_-]{1,64}$'
        OR p_object->>'payment_id' IS DISTINCT FROM original.provider_id
        OR p_object->>'currency' IS DISTINCT FROM original.currency
        OR provider_status IS NULL OR provider_status NOT IN ('succeeded','pending','canceled')
        OR jsonb_typeof(p_object->'amount_minor') IS DISTINCT FROM 'number'
        OR coalesce(p_object->>'amount_minor','') !~ '^[1-9][0-9]{0,12}$'
        THEN RETURN false; END IF;
      amount:=(p_object->>'amount_minor')::bigint;
      IF amount>original.amount_minor THEN RETURN false; END IF;

      -- Callers hold the original payment lock before changing a refund observation.
      SELECT * INTO known FROM platform.payment_reconciliation_inbox
        WHERE (workspace_id,business_id,shop_id,kind,object_id)
          =(original.workspace_id,original.business_id,original.shop_id,'REFUND',external_id)
        FOR UPDATE;
      IF known.refund_payment_movement_id IS NOT NULL AND (
        (known.refund_payment_movement_id,known.observed_amount_minor,known.observed_currency)
          IS DISTINCT FROM (original.id,amount,original.currency)
          OR (known.status='DONE' AND provider_status='canceled')
          OR (known.status='IGNORED' AND provider_status='succeeded')
      ) THEN RETURN false; END IF;
      -- Older successes can have a verified movement without a bound inbox row.
      SELECT * INTO recorded FROM app.payment_movements m
        WHERE (m.workspace_id,m.business_id,m.shop_id,m.provider,m.test,m.kind,m.provider_id)
          =(original.workspace_id,original.business_id,original.shop_id,'YOOKASSA',true,'REFUND',external_id);
      IF recorded.id IS NOT NULL AND (
        (recorded.payment_movement_id,recorded.amount_minor,recorded.currency)
          IS DISTINCT FROM (original.id,amount,original.currency)
          OR (recorded.reason IS NULL AND provider_status='canceled')
      ) THEN RETURN false; END IF;
      IF provider_status='pending' AND (
        known.status IN ('DONE','IGNORED') OR (recorded.id IS NOT NULL AND recorded.reason IS NULL)
      ) THEN RETURN true; END IF;

      SELECT * INTO d FROM platform.payment_refund_intents r
        WHERE (r.workspace_id,r.business_id,r.shop_id,r.payment_movement_id,r.amount_minor)
          =(original.workspace_id,original.business_id,original.shop_id,original.id,amount)
          AND r.first_request_at IS NOT NULL
          AND (r.provider_id=external_id
            OR (r.provider_id IS NULL AND r.id::text=p_object->>'refund_intent_id'))
          AND (p_object->>'refund_intent_id' IS NULL OR p_object->>'refund_intent_id'=r.id::text)
        FOR UPDATE;
      IF provider_status='succeeded' THEN
        SELECT coalesce(sum(m.amount_minor),0) INTO prior_refunds FROM app.payment_movements m
          WHERE (m.workspace_id,m.business_id,m.payment_movement_id,m.kind,m.currency)
            =(original.workspace_id,original.business_id,original.id,'REFUND',original.currency)
            AND m.reason IS NULL AND m.provider_id<>external_id;
        IF prior_refunds+amount>original.amount_minor THEN RETURN false; END IF;
        INSERT INTO app.payment_movements(workspace_id,business_id,shop_id,kind,provider_id,
          attempt_id,payment_movement_id,amount_minor,currency,credited,verified_at)
        VALUES(original.workspace_id,original.business_id,original.shop_id,'REFUND',external_id,
          original.attempt_id,original.id,amount,original.currency,original.credited,moment)
        ON CONFLICT(provider,shop_id,test,kind,provider_id) DO NOTHING;
        IF NOT EXISTS(
          SELECT 1 FROM app.payment_movements m WHERE
            (m.workspace_id,m.business_id,m.payment_movement_id,m.provider_id,m.kind,m.amount_minor,m.currency)
            =(original.workspace_id,original.business_id,original.id,external_id,'REFUND',amount,original.currency)
            AND m.reason IS NULL
        ) THEN RETURN false; END IF;
      END IF;

      IF d.id IS NOT NULL AND d.status IN ('PENDING','UNKNOWN') THEN
        UPDATE platform.payment_refund_intents SET provider_id=external_id,
          status=CASE provider_status WHEN 'succeeded' THEN 'SUCCEEDED' WHEN 'canceled' THEN 'REJECTED'
            ELSE 'PENDING' END,
          lease_token=NULL,lease_until=NULL,
          available_at=moment+make_interval(secs=>least(120,2 ^ least(d.attempts,7)))
        WHERE id=d.id;
      END IF;
      -- Preserve final evidence from the very first authenticated observation.
      -- The original payment lock makes it authoritative for later list snapshots.
      next_status:=CASE provider_status WHEN 'succeeded' THEN 'DONE' WHEN 'canceled' THEN 'IGNORED'
        ELSE 'READY' END;
      IF next_status<>'READY' OR d.id IS NULL OR known.refund_payment_movement_id IS NOT NULL THEN
        INSERT INTO platform.payment_reconciliation_inbox AS q(
          workspace_id,business_id,shop_id,kind,object_id,attempt_id,refund_payment_movement_id,status,
          observed_amount_minor,observed_currency,available_at,deadline
        ) VALUES(original.workspace_id,original.business_id,original.shop_id,'REFUND',external_id,
          original.attempt_id,original.id,next_status,amount,original.currency,
          moment+interval '1 minute',moment+interval '24 hours'
        ) ON CONFLICT(shop_id,kind,object_id) DO UPDATE SET
          attempt_id=EXCLUDED.attempt_id,refund_payment_movement_id=EXCLUDED.refund_payment_movement_id,
          observed_amount_minor=EXCLUDED.observed_amount_minor,observed_currency=EXCLUDED.observed_currency,
          status=CASE WHEN EXCLUDED.status='READY' AND q.status='LEASED' THEN q.status ELSE EXCLUDED.status END,
          reason=NULL,
          lease_token=CASE WHEN EXCLUDED.status='READY' THEN q.lease_token END,
          lease_until=CASE WHEN EXCLUDED.status='READY' THEN q.lease_until END,
          available_at=CASE WHEN q.refund_payment_movement_id IS NULL AND q.status<>'LEASED'
            THEN EXCLUDED.available_at ELSE q.available_at END
        WHERE (q.workspace_id,q.business_id)=(EXCLUDED.workspace_id,EXCLUDED.business_id)
          AND (q.status NOT IN ('DONE','IGNORED')
            OR (q.status=EXCLUDED.status AND q.refund_payment_movement_id IS NULL))
          AND (q.refund_payment_movement_id IS NULL OR
            (q.refund_payment_movement_id,q.observed_amount_minor,q.observed_currency)
              =(EXCLUDED.refund_payment_movement_id,EXCLUDED.observed_amount_minor,EXCLUDED.observed_currency));
      END IF;
      RETURN true;
    END $$""",
    REFUND_CLAIM: r"""CREATE FUNCTION platform.payment_refund_claim(p_shops jsonb)
    RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE d platform.payment_refund_intents%ROWTYPE; external_payment_id text;
      moment timestamptz:=clock_timestamp();
    BEGIN
      PERFORM platform.turn_require_isolation();
      IF current_database()<>'asm_test' OR coalesce(current_setting('asm.actor_kind',true),'')<>''
        OR jsonb_typeof(p_shops) IS DISTINCT FROM 'array'
        THEN RETURN NULL; END IF;
      SELECT r.* INTO d FROM platform.payment_refund_intents r
        JOIN platform.payment_checkout_test_shops shop USING(workspace_id,business_id,shop_id)
        JOIN jsonb_to_recordset(p_shops) AS configured(workspace_id uuid,business_id uuid,shop_id text)
          USING(workspace_id,business_id,shop_id)
      WHERE r.status IN ('PENDING','UNKNOWN') AND r.available_at<=moment
        AND (r.lease_until IS NULL OR r.lease_until<=moment)
      ORDER BY r.available_at,r.id FOR UPDATE OF r SKIP LOCKED LIMIT 1;
      IF NOT FOUND THEN RETURN NULL; END IF;
      UPDATE platform.payment_refund_intents SET lease_token=gen_random_uuid(),
        lease_until=clock_timestamp()+interval '60 seconds',
        attempts=least(d.attempts::bigint+1,2147483647)::integer
      WHERE id=d.id RETURNING * INTO d;
      SELECT provider_id INTO STRICT external_payment_id FROM app.payment_movements
        WHERE (workspace_id,business_id,id)=(d.workspace_id,d.business_id,d.payment_movement_id);
      RETURN jsonb_build_object('id',d.id,'lease_token',d.lease_token,'workspace_id',d.workspace_id,
        'business_id',d.business_id,'shop_id',d.shop_id,'payment_id',external_payment_id,
        'amount_minor',d.amount_minor,'provider_id',d.provider_id,
        'first_request_at',platform.quote_timestamp(d.first_request_at));
    END $$""",
    REFUND_BEGIN: r"""CREATE FUNCTION platform.payment_refund_begin(
      p_id uuid,p_claim uuid,p_payment jsonb,p_refunds jsonb
    ) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE d platform.payment_refund_intents%ROWTYPE; m app.payment_movements%ROWTYPE;
      authorized boolean; verified boolean:=false; rejected boolean:=false; ok boolean;
      observed jsonb; correlated text; correlations integer:=0; listed_refunded numeric;
      listed_pending numeric; already_returned numeric; held numeric;
      moment timestamptz; send_before timestamptz;
    BEGIN
      PERFORM platform.turn_require_isolation();
      IF current_database()<>'asm_test' OR coalesce(current_setting('asm.actor_kind',true),'')<>''
        THEN RETURN NULL; END IF;
      SELECT * INTO d FROM platform.payment_refund_intents
        WHERE id=p_id AND lease_token=p_claim AND lease_until>clock_timestamp()
          AND status IN ('PENDING','UNKNOWN') AND provider_id IS NULL;
      IF NOT FOUND THEN RETURN NULL; END IF;

      -- Match the owner's authorization before locking the receipt. Refund writes
      -- then take the receipt lock before their own row, including the webhook path.
      authorized:=platform.messaging_lock_owner(d.workspace_id,d.actor_id) IS TRUE;
      PERFORM 1 FROM app.businesses WHERE (workspace_id,id,status)=(d.workspace_id,d.business_id,'ACTIVE')
        FOR SHARE;
      authorized:=authorized AND FOUND;
      SELECT * INTO STRICT m FROM app.payment_movements
        WHERE (workspace_id,business_id,id,shop_id,kind,currency)
          =(d.workspace_id,d.business_id,d.payment_movement_id,d.shop_id,'PAYMENT','RUB')
        FOR UPDATE;
      SELECT * INTO d FROM platform.payment_refund_intents
        WHERE id=p_id AND lease_token=p_claim AND status IN ('PENDING','UNKNOWN')
          AND provider_id IS NULL FOR UPDATE;
      IF NOT FOUND OR d.lease_until<=clock_timestamp() OR d.first_dispatch_lease=p_claim
        THEN RETURN NULL; END IF;

      IF p_payment->>'id'=m.provider_id AND p_payment->>'shop_id'=m.shop_id
        AND p_payment->>'status'='succeeded' AND p_payment->'test'='true'::jsonb
        AND p_payment->'paid'='true'::jsonb AND p_payment->>'currency'=m.currency
        AND p_payment->>'amount_minor'=m.amount_minor::text
        AND jsonb_typeof(p_payment->'refunded_minor')='number'
        AND p_payment->>'refunded_minor' ~ '^(0|[1-9][0-9]{0,12})$'
        AND jsonb_typeof(p_refunds)='array' AND octet_length(p_refunds::text)<=262144
      THEN
        verified:=NOT EXISTS (
          SELECT 1 FROM jsonb_array_elements(p_refunds) x
          WHERE x->>'payment_id' IS DISTINCT FROM m.provider_id
            OR x->>'currency' IS DISTINCT FROM m.currency
            OR coalesce(x->>'id','') !~ '^[a-zA-Z0-9_-]{1,64}$'
            OR coalesce(x->>'status','') NOT IN ('succeeded','pending','canceled')
            OR jsonb_typeof(x->'amount_minor') IS DISTINCT FROM 'number'
            OR coalesce(x->>'amount_minor','') !~ '^[1-9][0-9]{0,12}$'
        );
        IF verified THEN
          SELECT coalesce(sum((x->>'amount_minor')::numeric) FILTER (WHERE x->>'status'='succeeded'),0),
            coalesce(sum((x->>'amount_minor')::numeric) FILTER (WHERE x->>'status'='pending'),0),
            count(*)=count(DISTINCT x->>'id') AND coalesce(max((x->>'amount_minor')::bigint),0)<=m.amount_minor
          INTO listed_refunded,listed_pending,verified FROM jsonb_array_elements(p_refunds) x;
          verified:=verified AND listed_refunded=(p_payment->>'refunded_minor')::numeric
            AND listed_refunded<=m.amount_minor;
        END IF;
      END IF;

      IF verified THEN
        IF d.first_request_at IS NOT NULL THEN
          SELECT count(*),min(x->>'id') INTO correlations,correlated
          FROM jsonb_array_elements(p_refunds) x
          WHERE x->>'refund_intent_id'=d.id::text AND x->>'amount_minor'=d.amount_minor::text;
        END IF;
        FOR observed IN SELECT value FROM jsonb_array_elements(p_refunds) LOOP
          IF correlations=1 AND observed->>'id'=correlated THEN CONTINUE; END IF;
          IF observed->>'refund_intent_id'=d.id::text THEN
            observed:=observed-'refund_intent_id';
          END IF;
          ok:=platform.payment_refund_observe(m,observed);
          verified:=verified AND ok;
        END LOOP;

        IF verified AND correlations=1 AND d.lease_until>clock_timestamp() THEN
          UPDATE platform.payment_refund_intents SET provider_id=correlated WHERE id=d.id;
          RETURN jsonb_build_object('provider_id',correlated);
        END IF;
      END IF;

      SELECT b.refunded,b.reserved INTO already_returned,held
        FROM platform.payment_activity_balance(d.workspace_id,d.business_id,m.id,m.amount_minor,false) b;
      moment:=clock_timestamp();
      send_before:=least(moment+interval '5 seconds',d.lease_until-interval '10 seconds',
        coalesce(d.first_request_at,moment)+interval '24 hours'-interval '10 seconds');

      IF d.first_request_at IS NULL THEN
        rejected:=NOT authorized OR (verified AND (
          p_payment->'refundable'='false'::jsonb
          OR already_returned+held>m.amount_minor
          OR listed_refunded+listed_pending+d.amount_minor>m.amount_minor
          OR m.amount_minor-listed_refunded-listed_pending-d.amount_minor BETWEEN 1 AND 99
        ));
      END IF;
      IF d.first_request_at IS NOT NULL AND verified AND EXISTS (
        SELECT 1 FROM jsonb_array_elements(p_refunds) x
          WHERE x->>'amount_minor'=d.amount_minor::text AND x->>'status'<>'canceled'
      ) THEN
        -- A lost response cannot bind the intent to an amount-only match.
        verified:=false;
      END IF;

      IF authorized AND verified AND NOT rejected AND correlations=0
        AND p_payment->'refundable' IS DISTINCT FROM 'false'::jsonb
        AND already_returned+held<=m.amount_minor
        AND listed_refunded+listed_pending+d.amount_minor<=m.amount_minor
        AND m.amount_minor-listed_refunded-listed_pending-d.amount_minor NOT BETWEEN 1 AND 99
        AND moment<send_before THEN
        UPDATE platform.payment_refund_intents SET
          first_request_at=coalesce(first_request_at,moment),
          first_dispatch_lease=coalesce(first_dispatch_lease,p_claim),status='UNKNOWN'
          WHERE id=d.id;
        RETURN jsonb_build_object('idempotence_key',d.idempotence_key,'request_body',d.request_body,
          'request_sha256',d.request_sha256,'send_before',platform.quote_timestamp(send_before));
      END IF;

      UPDATE platform.payment_refund_intents SET
        status=CASE WHEN rejected THEN 'REJECTED' WHEN d.first_request_at IS NOT NULL THEN 'UNKNOWN'
          ELSE 'PENDING' END,
        lease_token=NULL,lease_until=NULL,
        available_at=moment+make_interval(secs=>least(120,2 ^ least(d.attempts,7)))
      WHERE id=d.id;
      RETURN NULL;
    END $$""",
    REFUND_FINISH: r"""CREATE FUNCTION platform.payment_refund_finish(
      p_id uuid,p_claim uuid,p_object jsonb
    ) RETURNS void LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE d platform.payment_refund_intents%ROWTYPE; m app.payment_movements%ROWTYPE;
    BEGIN
      PERFORM platform.turn_require_isolation();
      IF current_database()<>'asm_test' OR coalesce(current_setting('asm.actor_kind',true),'')<>''
        THEN RETURN; END IF;
      SELECT * INTO d FROM platform.payment_refund_intents
        WHERE id=p_id AND lease_token=p_claim AND lease_until>clock_timestamp()
          AND status IN ('PENDING','UNKNOWN');
      IF NOT FOUND THEN RETURN; END IF;
      SELECT * INTO STRICT m FROM app.payment_movements
        WHERE (workspace_id,business_id,id,shop_id,kind,currency)
          =(d.workspace_id,d.business_id,d.payment_movement_id,d.shop_id,'PAYMENT','RUB')
        FOR UPDATE;
      SELECT * INTO d FROM platform.payment_refund_intents
        WHERE id=p_id AND lease_token=p_claim AND status IN ('PENDING','UNKNOWN') FOR UPDATE;
      IF NOT FOUND OR d.lease_until<=clock_timestamp() THEN RETURN; END IF;

      IF p_object=jsonb_build_object('first_post_rejected',true) AND d.first_dispatch_lease=p_claim
        AND d.status='UNKNOWN' AND d.provider_id IS NULL THEN
        UPDATE platform.payment_refund_intents SET status='REJECTED',lease_token=NULL,lease_until=NULL
          WHERE id=d.id;
        RETURN;
      END IF;
      IF d.first_request_at IS NOT NULL AND p_object->>'amount_minor'=d.amount_minor::text
        AND ((d.provider_id IS NOT NULL AND p_object->>'id'=d.provider_id)
          OR (d.provider_id IS NULL AND p_object->>'refund_intent_id'=d.id::text))
        AND (p_object->>'refund_intent_id' IS NULL OR p_object->>'refund_intent_id'=d.id::text)
        AND platform.payment_refund_observe(m,p_object) THEN
        RETURN;
      END IF;
      UPDATE platform.payment_refund_intents SET lease_token=NULL,lease_until=NULL,
        status=CASE WHEN d.first_request_at IS NULL THEN 'PENDING' ELSE 'UNKNOWN' END,
        available_at=clock_timestamp()+make_interval(secs=>least(120,2 ^ least(d.attempts,7)))
      WHERE id=d.id;
    END $$""",
}

FUNCTIONS[ELIGIBILITY] = r"""CREATE FUNCTION platform.scheduling_paid_hold_problem(
      o app.payment_obligations,h app.reservation_holds,slot app.availability_options,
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
      IF NOT EXISTS(
        SELECT 1 FROM app.availability_offers f
        JOIN app.quotes q ON (q.workspace_id,q.business_id,q.id,q.request_id,q.conversation_id,q.client_id)
          =(f.workspace_id,f.business_id,f.quote_id,f.request_id,f.conversation_id,f.client_id)
        JOIN app.service_requests d ON (d.workspace_id,d.business_id,d.id,d.conversation_id,d.client_id)
          =(q.workspace_id,q.business_id,q.request_id,q.conversation_id,q.client_id)
        JOIN app.service_sessions s ON (s.workspace_id,s.id,s.order_id)
          =(f.workspace_id,f.session_id,f.order_id)
        WHERE (f.workspace_id,f.business_id,f.id,f.resource_id,f.session_id)
          =(h.workspace_id,h.business_id,slot.offer_id,h.resource_id,h.session_id)
          AND (f.quote_id,f.order_id,f.terms_sha256,f.session_id,f.deposit)
            =(o.quote_id,o.order_id,o.terms_sha256,o.session_id,q.material->'deposit')
          AND f.terms_sha256=q.terms_sha256
          AND s.status='PLANNED' AND s.scheduled_at IS NULL
      ) THEN RETURN 'AGREEMENT_CHANGED'; END IF;
      RETURN NULL;
    END $$"""

RUNTIME = (COMMAND, ACTIVITY, REFUND_CLAIM, REFUND_BEGIN, REFUND_FINISH)


def dependencies():
    from pathlib import Path

    from alembic.script import ScriptDirectory

    scripts = op.get_context().script or ScriptDirectory(str(Path(__file__).resolve().parents[1]))
    paid = scripts.get_revision(down_revision).module
    recon, checkout, delivery, appointments, rescheduling, profile, callers = paid.dependencies()
    _, previous = paid.changed_functions(checkout, delivery, appointments, rescheduling)
    profile, callers = paid.schema_sql(recon, profile, callers, paid.FUNCTIONS | previous)
    return paid, recon, checkout, profile, callers


def refund_reconciliation(recon, checkout):
    receive = checkout.replace(
        recon.FUNCTIONS[recon.RECEIVE],
        "      WHERE q.notified_event IS NULL",
        """      WHERE (q.refund_payment_movement_id IS NULL OR q.status<>'IGNORED') AND (
        q.notified_event IS NULL""",
    )
    receive = checkout.replace(
        receive,
        "OR (q.notified_event='payment.canceled' AND p_event='payment.succeeded');",
        "OR (q.notified_event='payment.canceled' AND p_event='payment.succeeded'));",
    )
    claim = (
        recon.FUNCTIONS[recon.CLAIM]
        .replace(
            "          AND attempts>0 AND",
            "          AND refund_payment_movement_id IS NULL AND attempts>0 AND",
        )
        .replace(
            "WHERE shop_id=ANY(verified_shops) AND attempts<6",
            "WHERE shop_id=ANY(verified_shops) AND (attempts<6 OR refund_payment_movement_id IS NOT NULL)",
        )
        .replace(
            "(attempts=0 OR deadline>moment)",
            "(attempts=0 OR deadline>moment OR refund_payment_movement_id IS NOT NULL)",
        )
        .replace(
            "status='LEASED',attempts=attempts+1", "status='LEASED',attempts=least(attempts+1,6)"
        )
    )
    retry = checkout.replace(
        recon.FUNCTIONS[recon.RETRY],
        "CASE WHEN q.attempts<6 AND q.deadline>moment THEN 'READY' ELSE 'REVIEW' END",
        """CASE WHEN q.refund_payment_movement_id IS NOT NULL OR (q.attempts<6 AND q.deadline>moment)
        THEN 'READY' ELSE 'REVIEW' END""",
    )
    retry = checkout.replace(
        retry,
        "          WHEN p_reason='UNCONFIRMED_PAYMENT' THEN least(q.deadline,",
        """          -- A known pending refund needs only GET and retains its reserve through failures.
          WHEN q.refund_payment_movement_id IS NOT NULL THEN
            moment+make_interval(secs=>least(600,60*power(2,greatest(q.attempts-1,0))))
          WHEN p_reason='UNCONFIRMED_PAYMENT' THEN least(q.deadline,""",
    )
    finish = checkout.replace(
        recon.FUNCTIONS[recon.FINISH],
        """      SELECT * INTO q FROM platform.payment_reconciliation_inbox
      WHERE id=p_id AND status='LEASED' AND lease_token=p_claim FOR UPDATE;""",
        """      -- Refund authorization, lookup and settlement use the original payment lock first.
      SELECT * INTO q FROM platform.payment_reconciliation_inbox
      WHERE id=p_id AND status='LEASED' AND lease_token=p_claim;
      IF NOT FOUND OR q.lease_until<=clock_timestamp() THEN RETURN 'STALE'; END IF;
      IF q.kind='REFUND' AND p_object->>'id'=q.object_id
        AND p_object->>'payment_id' ~ '^[a-zA-Z0-9_-]{1,64}$' THEN
        SELECT * INTO original FROM app.payment_movements
        WHERE (workspace_id,business_id,shop_id,provider,test,kind,provider_id)
          =(q.workspace_id,q.business_id,q.shop_id,'YOOKASSA',true,'PAYMENT',p_object->>'payment_id')
          AND (q.refund_payment_movement_id IS NULL OR id=q.refund_payment_movement_id)
        FOR UPDATE;
      END IF;
      SELECT * INTO q FROM platform.payment_reconciliation_inbox
      WHERE id=p_id AND status='LEASED' AND lease_token=p_claim FOR UPDATE;""",
    )
    finish = checkout.replace(
        finish,
        "      provider_status:=p_object->>'status';",
        """      provider_status:=p_object->>'status';
      IF q.refund_payment_movement_id IS NOT NULL THEN
        IF original.id IS DISTINCT FROM q.refund_payment_movement_id
          OR p_object->>'id' IS DISTINCT FROM q.object_id
          OR p_object->>'amount_minor' IS DISTINCT FROM q.observed_amount_minor::text
          OR p_object->>'currency' IS DISTINCT FROM q.observed_currency
          THEN RETURN platform.payment_reconciliation_retry(q,'REFUND_MISMATCH'); END IF;
        IF provider_status='pending' THEN
          RETURN platform.payment_reconciliation_retry(q,'UNCONFIRMED_PAYMENT');
        END IF;
        IF provider_status IN ('succeeded','canceled') AND platform.payment_refund_observe(original,p_object) THEN
          RETURN CASE WHEN provider_status='succeeded' THEN 'DONE' ELSE 'IGNORED' END;
        END IF;
        RETURN platform.payment_reconciliation_retry(q,'REFUND_MISMATCH');
      END IF;""",
    )
    finish = checkout.replace(
        finish,
        """      ELSIF provider_status='canceled' THEN next_status:='IGNORED';
      ELSIF provider_status IN ('pending','waiting_for_capture') THEN
        RETURN platform.payment_reconciliation_retry(q,'UNCONFIRMED_PAYMENT');""",
        """      ELSIF provider_status='canceled' THEN
        IF q.kind='REFUND' THEN
          IF q.lease_until<=clock_timestamp() THEN RETURN 'STALE'; END IF;
          IF original.id IS NOT NULL AND platform.payment_refund_observe(original,p_object) THEN
            RETURN 'IGNORED';
          END IF;
          problem:='REFUND_MISMATCH';
        ELSE next_status:='IGNORED'; END IF;
      ELSIF provider_status IN ('pending','waiting_for_capture') THEN
        IF q.kind='REFUND' AND provider_status='pending' AND original.id IS NOT NULL
          AND q.lease_until>clock_timestamp() AND platform.payment_refund_observe(original,p_object) THEN
          SELECT * INTO STRICT q FROM platform.payment_reconciliation_inbox WHERE id=p_id;
        END IF;
        RETURN platform.payment_reconciliation_retry(q,'UNCONFIRMED_PAYMENT');""",
    )
    finish = checkout.replace(
        finish,
        """          SELECT * INTO original FROM app.payment_movements
          WHERE (workspace_id,business_id,shop_id,provider,test,kind,provider_id)
            =(q.workspace_id,q.business_id,q.shop_id,'YOOKASSA',true,'PAYMENT',p_object->>'payment_id')
          FOR UPDATE;
          IF NOT FOUND THEN""",
        "          IF original.id IS NULL THEN",
    )
    finish = checkout.replace(
        finish,
        "AND m.kind='REFUND' AND m.currency=original.currency AND m.reason IS NULL;",
        """AND m.kind='REFUND' AND m.currency=original.currency AND m.reason IS NULL
            AND m.provider_id<>q.object_id;""",
    )
    finish = checkout.replace(
        finish,
        "      IF next_status='DONE' THEN\n        INSERT INTO app.payment_movements(",
        """      IF next_status='DONE' AND q.kind='REFUND' AND problem IS NULL THEN
        IF platform.payment_refund_observe(original,p_object) THEN RETURN 'DONE'; END IF;
        next_status:='REVIEW'; problem:='REFUND_MISMATCH';
      ELSIF next_status='DONE' THEN
        INSERT INTO app.payment_movements(""",
    )
    return {recon.RECEIVE: receive, recon.CLAIM: claim, recon.RETRY: retry, recon.FINISH: finish}


def changed_functions(paid, recon, checkout):
    _, scoped, _, _ = recon.prior_sql()
    before = {
        checkout.SCOPED: recon.scoped_sql(checkout, scoped),
        recon.VIEW: recon.FUNCTIONS[recon.VIEW],
        **{
            signature: recon.FUNCTIONS[signature]
            for signature in (recon.RECEIVE, recon.CLAIM, recon.RETRY, recon.FINISH)
        },
    } | {key: paid.FUNCTIONS[key] for key in (paid.NET, paid.APPLY, paid.DELIVERY, paid.REVIEWS)}

    # The original internal obligation function also validates immutable hold,
    # quote and acceptance links. NULL is the private owner-recording mode,
    # where an expired hold can retain a real payment and needs no M8.1 receipt.
    opened = before[checkout.SCOPED].replace(
        "OR p_automatic", "OR p_automatic IS DISTINCT FROM false"
    )
    opened = checkout.replace(
        opened, "NOT p_automatic AND p_key IS NULL", "p_automatic IS FALSE AND p_key IS NULL"
    )
    opened = checkout.replace(
        opened,
        "hold_status<>'HELD' AND (p_automatic OR NOT EXISTS(",
        "hold_status<>'HELD' AND p_automatic IS NOT NULL AND (p_automatic OR NOT EXISTS(",
    )

    view = before[recon.VIEW]
    begin = view.index("      SELECT\n")
    end = view.index("      SELECT q.reason", begin)
    view = (
        view[:begin]
        + """      SELECT t.received,t.refunded,t.credited INTO received,refunded,credited
      FROM platform.payment_activity_totals(o.workspace_id,o.business_id,o.id,NULL) t;

"""
        + view[end:]
    )

    net = r"""CREATE OR REPLACE FUNCTION platform.paid_hold_net(a app.payment_checkout_attempts)
    RETURNS numeric LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
      SELECT credited FROM platform.payment_activity_totals(a.workspace_id,a.business_id,a.obligation_id,a.hold_id)
    $$"""

    apply = before[paid.APPLY]
    apply = checkout.replace(
        apply,
        "      a app.payment_checkout_attempts%ROWTYPE; c app.conversations%ROWTYPE;",
        """      a record; checkout app.payment_checkout_attempts%ROWTYPE;
      c app.conversations%ROWTYPE;""",
    ).replace(
        "current_database()<>'asm_test'", "current_database() NOT IN ('asm_local','asm_test')"
    )
    begin = apply.index("      SELECT p.* INTO STRICT a")
    end = apply.index("      SELECT * INTO STRICT c", begin)
    apply = (
        apply[:begin]
        + """      SELECT p.workspace_id,p.business_id,p.id AS attempt_id,NULL::uuid AS manual_movement_id,
        p.hold_id,p.obligation_id,p.session_id,p.allocation_id,p.client_id,p.conversation_id,
        p.connection_id,p.timezone,p.control_generation
      INTO a FROM app.payment_movements m
        JOIN app.payment_checkout_attempts p
          ON (p.workspace_id,p.business_id,p.shop_id,p.id)=(m.workspace_id,m.business_id,m.shop_id,m.attempt_id)
        WHERE (m.workspace_id,m.id,m.kind,p.connection_id)=(j.workspace_id,j.id,'PAYMENT',j.connection_id)
          AND m.credited;
      IF NOT FOUND THEN
        SELECT m.workspace_id,m.business_id,NULL::uuid AS attempt_id,m.id AS manual_movement_id,
          m.hold_id,m.obligation_id,held.session_id,held.allocation_id,f.client_id,f.conversation_id,
          j.connection_id,f.timezone,m.control_generation
        INTO STRICT a FROM platform.manual_payment_movements m
          JOIN app.reservation_holds held ON (held.workspace_id,held.business_id,held.id)
            =(m.workspace_id,m.business_id,m.hold_id)
          JOIN app.availability_options s ON (s.workspace_id,s.business_id,s.id)
            =(held.workspace_id,held.business_id,held.option_id)
          JOIN app.availability_offers f ON (f.workspace_id,f.business_id,f.id)
            =(s.workspace_id,s.business_id,s.offer_id)
          WHERE (m.workspace_id,m.id,m.kind)=(j.workspace_id,j.id,'PAYMENT');
      END IF;
"""
        + apply[end:]
    )
    apply = checkout.replace(
        apply,
        "      net:=platform.paid_hold_net(a);",
        """      SELECT t.credited INTO STRICT net FROM platform.payment_activity_totals(
        a.workspace_id,a.business_id,a.obligation_id,a.hold_id) t;""",
    )
    apply = checkout.replace(
        apply,
        "        problem:=platform.scheduling_paid_hold_problem(a,h,slot,resource,moment);",
        """        problem:=platform.scheduling_paid_hold_problem(o,h,slot,resource,moment);
        IF problem IS NULL AND a.attempt_id IS NOT NULL THEN
          SELECT * INTO STRICT checkout FROM app.payment_checkout_attempts
            WHERE (workspace_id,business_id,id)=(a.workspace_id,a.business_id,a.attempt_id);
          problem:=platform.scheduling_paid_hold_problem(checkout,h,slot,resource,moment);
        END IF;""",
    )
    apply = checkout.replace(
        apply,
        """          attempt_id,appointment_id,message_id,outbox_id,issue,credited_minor)
          VALUES(a.workspace_id,a.business_id,h.id,o.id,a.id,booking,message,box,""",
        """          attempt_id,manual_movement_id,control_generation,appointment_id,message_id,outbox_id,issue,credited_minor)
          VALUES(a.workspace_id,a.business_id,h.id,o.id,a.attempt_id,a.manual_movement_id,
            a.control_generation,booking,message,box,""",
    )
    delivery = (
        before[paid.DELIVERY]
        .replace("a app.payment_checkout_attempts%ROWTYPE", "a record")
        .replace(
            "current_database()<>'asm_test'", "current_database() NOT IN ('asm_local','asm_test')"
        )
    )
    begin = delivery.index("      SELECT * INTO STRICT a FROM app.payment_checkout_attempts")
    end = delivery.index("      PERFORM 1 FROM app.businesses", begin)
    delivery = (
        delivery[:begin]
        + """      SELECT h.workspace_id,h.business_id,h.id AS hold_id,h.allocation_id,h.session_id,
        f.client_id,f.conversation_id,j.connection_id,r.control_generation
      INTO STRICT a FROM app.reservation_holds h
      JOIN app.availability_options s ON (s.workspace_id,s.business_id,s.id)=(h.workspace_id,h.business_id,h.option_id)
      JOIN app.availability_offers f ON (f.workspace_id,f.business_id,f.id)=(s.workspace_id,s.business_id,s.offer_id)
      WHERE (h.workspace_id,h.business_id,h.id)=(r.workspace_id,r.business_id,r.hold_id);
"""
        + delivery[end:]
    )

    reviews = before[paid.REVIEWS]
    begin = reviews.index("          JOIN app.payment_checkout_attempts a")
    end = reviews.index("        ), page AS MATERIALIZED", begin)
    reviews = (
        reviews[:begin]
        + """          JOIN app.reservation_holds h ON (h.workspace_id,h.business_id,h.id)=(r.workspace_id,r.business_id,r.hold_id)
          JOIN app.availability_options s ON (s.workspace_id,s.business_id,s.id)=(h.workspace_id,h.business_id,h.option_id)
          JOIN app.availability_offers f ON (f.workspace_id,f.business_id,f.id)
            =(s.workspace_id,s.business_id,s.offer_id)
          CROSS JOIN LATERAL platform.payment_activity_totals(r.workspace_id,r.business_id,r.obligation_id,r.hold_id) totals
          WHERE totals.received>0
"""
        + reviews[end:]
    )
    reviews = checkout.replace(reviews, "'timezone',a.timezone", "'timezone',f.timezone")

    after = {
        checkout.SCOPED: opened,
        recon.VIEW: view,
        **refund_reconciliation(recon, checkout),
        paid.NET: net,
        paid.APPLY: apply,
        paid.DELIVERY: delivery,
        paid.REVIEWS: reviews,
    }
    return before, {
        name: sql.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)
        for name, sql in after.items()
    }


def schema_sql(paid, profile, callers, definitions):
    new_callers = {
        name: sql.replace(paid.PROFILE, PROFILE).replace("'0041'", "'0042'")
        for name, sql in callers.items()
    }
    additions = []
    extra = 0
    for signature, sql in (definitions | {paid.PROFILE: profile} | new_callers).items():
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
    profile = append_columns(profile, RESULTS, "manual_movement_id", "control_generation")
    profile = append_columns(profile, INBOX, "refund_payment_movement_id")
    profile = (
        profile.replace(paid.PROFILE, PROFILE)
        .replace(" AS (VALUES ", " AS (VALUES " + ",\n".join(additions) + ",\n", 1)
        .replace(
            "columns_expected(table_name,column_names) AS (VALUES ",
            "columns_expected(table_name,column_names) AS (VALUES " + ",\n".join(columns) + ",\n",
            1,
        )
        .replace("FROM functions)=488", f"FROM functions)={488 + extra}")
        .replace("FROM expected)=487", f"FROM expected)={487 + extra}")
        .replace("FROM tables)=107", "FROM tables)=109")
        .replace("FROM columns_expected)=107", "FROM columns_expected)=109")
        .replace(
            "FROM tables WHERE name IN (",
            "FROM tables WHERE name IN (" + ",".join(repr(table) for table in TABLES) + ",",
            1,
        )
        .replace("'0041'", "'0042'")
        .replace(paid.NONFUNCTION, NONFUNCTION)
    )
    return profile, new_callers


def append_columns(profile, table, *columns):
    match = re.search(r"\('" + re.escape(table) + r"',ARRAY\[([^\]]+)\]::text\[\]\)", profile)
    assert match is not None
    return (
        profile[: match.end(1)]
        + ","
        + ",".join(repr(column) for column in columns)
        + profile[match.end(1) :]
    )


def upgrade():
    paid, recon, checkout, profile, callers = dependencies()
    _, changed = changed_functions(paid, recon, checkout)
    for table, sql in TABLES.items():
        op.execute(sql)
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY payment_owner_migrator ON {table} TO asm_migrator USING(true) WITH CHECK(true)"
        )
        op.execute(f"REVOKE ALL ON {table} FROM PUBLIC,asm_runtime")
    op.execute(f"""ALTER TABLE {INBOX} ADD COLUMN refund_payment_movement_id uuid,
      ADD CONSTRAINT payment_reconciliation_refund_source
        FOREIGN KEY(workspace_id,business_id,attempt_id,shop_id,refund_payment_movement_id)
        REFERENCES app.payment_movements(workspace_id,business_id,attempt_id,shop_id,id),
      ADD CONSTRAINT payment_reconciliation_known_refund CHECK(refund_payment_movement_id IS NULL OR
        (kind='REFUND' AND attempt_id IS NOT NULL AND observed_amount_minor IS NOT NULL
          AND status IN ('READY','LEASED','DONE','IGNORED')))""")
    for sql in INDEXES:
        op.execute(sql)
    op.execute(f"""ALTER TABLE {RESULTS} ALTER COLUMN attempt_id DROP NOT NULL,
      ADD COLUMN manual_movement_id uuid,
      ADD COLUMN control_generation bigint,
      ADD CONSTRAINT paid_hold_result_source CHECK((attempt_id IS NULL)<>(manual_movement_id IS NULL)),
      ADD CONSTRAINT paid_hold_result_manual FOREIGN KEY(workspace_id,business_id,hold_id,obligation_id,manual_movement_id)
        REFERENCES {MANUAL}(workspace_id,business_id,hold_id,obligation_id,id)""")
    op.execute(f"""UPDATE {RESULTS} r SET control_generation=a.control_generation
      FROM app.payment_checkout_attempts a
      WHERE (a.workspace_id,a.business_id,a.id)=(r.workspace_id,r.business_id,r.attempt_id)""")
    op.execute(f"""ALTER TABLE {RESULTS} ALTER COLUMN control_generation SET NOT NULL,
      ADD CONSTRAINT paid_hold_result_generation CHECK(control_generation>0)""")

    for signature, sql in FUNCTIONS.items():
        op.execute(sql)
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC,asm_runtime")
        if signature in RUNTIME:
            op.execute(f"GRANT EXECUTE ON FUNCTION {signature} TO asm_runtime")
    for sql in changed.values():
        op.execute(sql)
    new_profile, new_callers = schema_sql(paid, profile, callers, FUNCTIONS | changed)
    for sql in new_callers.values():
        op.execute(sql)
    op.execute(new_profile)
    op.execute(f"REVOKE ALL ON FUNCTION {PROFILE} FROM PUBLIC,asm_runtime")


def downgrade():
    paid, recon, checkout, _, callers = dependencies()
    before, _ = changed_functions(paid, recon, checkout)
    op.execute(f"LOCK TABLE {RESULTS},{MANUAL},{REFUNDS},{INBOX} IN ACCESS EXCLUSIVE MODE")
    op.execute(f"""DO $$ BEGIN
      IF EXISTS(SELECT 1 FROM {MANUAL}) OR EXISTS(SELECT 1 FROM {REFUNDS})
        OR EXISTS(SELECT 1 FROM {INBOX} WHERE refund_payment_movement_id IS NOT NULL
          AND status IN ('READY','LEASED'))
        THEN RAISE EXCEPTION 'PAYMENT_OWNER_DURABLE_DATA' USING ERRCODE='55000'; END IF;
    END $$""")
    for sql in callers.values():
        op.execute(sql)
    op.execute(f"DROP FUNCTION {PROFILE}")
    for sql in before.values():
        op.execute(sql.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1))
    for signature in reversed(FUNCTIONS):
        op.execute(f"DROP FUNCTION {signature}")
    op.execute(f"""ALTER TABLE {RESULTS} ALTER COLUMN attempt_id SET NOT NULL,
      DROP COLUMN control_generation, DROP COLUMN manual_movement_id""")
    op.execute(f"ALTER TABLE {INBOX} DROP COLUMN refund_payment_movement_id")
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE {table}")
