"""Durable, authenticated merchant reconciliation for an existing checkout."""

import hashlib
import re

from alembic import op

revision = "0040"
down_revision = "0039"
branch_labels = None
depends_on = None

PROFILE = "platform.payment_reconciliation_schema_profile()"
NONFUNCTION = "17ec97b47c06838faeb7dbf678ca06169b61a3ce580eeea290f580a3016daa40"
INBOX = "platform.payment_reconciliation_inbox"
MOVEMENTS = "app.payment_movements"
RECEIVE = "platform.payment_reconciliation_receive(text,text,text)"
SEED = "platform.payment_reconciliation_seed()"
CLAIM = "platform.payment_reconciliation_claim(jsonb)"
RETRY = "platform.payment_reconciliation_retry(platform.payment_reconciliation_inbox,text)"
FINISH = "platform.payment_reconciliation_finish(uuid,uuid,jsonb)"
VIEW = "platform.payment_reconciliation_view(app.payment_obligations)"
REVIEWS_OWNER = "platform.payment_reconciliation_reviews_owner(uuid,uuid)"

TABLES = {
    INBOX: r"""CREATE TABLE platform.payment_reconciliation_inbox (
      id uuid PRIMARY KEY DEFAULT uuidv7(),
      workspace_id uuid NOT NULL,
      business_id uuid NOT NULL,
      shop_id text NOT NULL,
      kind text NOT NULL CHECK(kind IN ('PAYMENT','REFUND')),
      object_id text NOT NULL CHECK(object_id ~ '^[a-zA-Z0-9_-]{1,64}$'),
      attempt_id uuid,
      notified_event text CHECK(notified_event IN (
        'payment.waiting_for_capture','payment.succeeded','payment.canceled','refund.succeeded'
      )),
      notified_at timestamptz CHECK(isfinite(notified_at)),
      available_at timestamptz NOT NULL CHECK(isfinite(available_at)),
      deadline timestamptz NOT NULL CHECK(isfinite(deadline)),
      attempts integer NOT NULL DEFAULT 0 CHECK(attempts BETWEEN 0 AND 6),
      lease_token uuid,
      lease_until timestamptz CHECK(isfinite(lease_until)),
      status text NOT NULL DEFAULT 'READY' CHECK(status IN ('READY','LEASED','DONE','IGNORED','REVIEW')),
      reason text CHECK(reason IN ('GET_UNAVAILABLE','ID_MISMATCH','MERCHANT_MISMATCH','MODE_MISMATCH',
        'CURRENCY_MISMATCH','AMOUNT_MISMATCH','UNBOUND_PAYMENT','BINDING_CONFLICT',
        'UNCONFIRMED_PAYMENT','PAYMENT_UNVERIFIED','REFUND_MISMATCH','INVALID_OBJECT')),
      observed_amount_minor bigint CHECK(observed_amount_minor BETWEEN 1 AND 9999999999999),
      observed_currency text CHECK(observed_currency ~ '^[A-Z]{3}$'),
      UNIQUE(shop_id,kind,object_id),
      FOREIGN KEY(workspace_id,business_id,shop_id)
        REFERENCES platform.payment_checkout_test_shops(workspace_id,business_id,shop_id),
      FOREIGN KEY(workspace_id,business_id,attempt_id)
        REFERENCES app.payment_checkout_attempts(workspace_id,business_id,id),
      CHECK((lease_token IS NULL)=(lease_until IS NULL)),
      CHECK((status='LEASED')=(lease_token IS NOT NULL)),
      CHECK((notified_event IS NULL)=(notified_at IS NULL)),
      CHECK((observed_amount_minor IS NULL)=(observed_currency IS NULL))
    )""",
    MOVEMENTS: r"""CREATE TABLE app.payment_movements (
      workspace_id uuid NOT NULL,
      business_id uuid NOT NULL,
      id uuid NOT NULL DEFAULT uuidv7(),
      shop_id text NOT NULL,
      provider text NOT NULL DEFAULT 'YOOKASSA' CHECK(provider='YOOKASSA'),
      test boolean NOT NULL DEFAULT true CHECK(test),
      kind text NOT NULL CHECK(kind IN ('PAYMENT','REFUND')),
      provider_id text NOT NULL CHECK(provider_id ~ '^[a-zA-Z0-9_-]{1,64}$'),
      attempt_id uuid NOT NULL,
      payment_movement_id uuid,
      amount_minor bigint NOT NULL CHECK(amount_minor BETWEEN 1 AND 9999999999999),
      currency text NOT NULL CHECK(currency ~ '^[A-Z]{3}$'),
      credited boolean NOT NULL,
      reason text CHECK(reason IN ('CURRENCY_MISMATCH','AMOUNT_MISMATCH','REFUND_MISMATCH')),
      verified_at timestamptz NOT NULL CHECK(isfinite(verified_at)),
      PRIMARY KEY(workspace_id,business_id,id),
      UNIQUE(provider,shop_id,test,kind,provider_id),
      UNIQUE(workspace_id,business_id,attempt_id,shop_id,id),
      FOREIGN KEY(workspace_id,business_id,shop_id)
        REFERENCES platform.payment_checkout_test_shops(workspace_id,business_id,shop_id),
      FOREIGN KEY(workspace_id,business_id,attempt_id)
        REFERENCES app.payment_checkout_attempts(workspace_id,business_id,id),
      FOREIGN KEY(workspace_id,business_id,attempt_id,shop_id,payment_movement_id)
        REFERENCES app.payment_movements(workspace_id,business_id,attempt_id,shop_id,id),
      CHECK((kind='REFUND')=(payment_movement_id IS NOT NULL)),
      CHECK(NOT credited OR (currency='RUB' AND reason IS NULL))
    )""",
}

INDEXES = (
    """CREATE INDEX payment_reconciliation_due ON platform.payment_reconciliation_inbox
        (shop_id,available_at,id) WHERE status IN ('READY','LEASED')
          OR (status='REVIEW' AND attempts=0 AND reason='GET_UNAVAILABLE')""",
    """CREATE INDEX payment_reconciliation_attempt ON platform.payment_reconciliation_inbox
        (workspace_id,business_id,attempt_id) WHERE attempt_id IS NOT NULL""",
    """CREATE INDEX payment_reconciliation_unbound ON platform.payment_reconciliation_inbox
        (workspace_id,business_id,id DESC) WHERE kind='PAYMENT' AND status='REVIEW'
          AND reason='UNBOUND_PAYMENT' AND attempt_id IS NULL
          AND observed_amount_minor IS NOT NULL AND observed_currency IS NOT NULL""",
    """CREATE INDEX payment_movements_parent ON app.payment_movements
        (workspace_id,business_id,payment_movement_id) WHERE payment_movement_id IS NOT NULL""",
)

SEED_KNOWN = """INSERT INTO platform.payment_reconciliation_inbox(
  workspace_id,business_id,shop_id,kind,object_id,attempt_id,available_at,deadline
)
SELECT workspace_id,business_id,shop_id,'PAYMENT',provider_id,id,
  clock_timestamp()+interval '30 seconds',clock_timestamp()+interval '24 hours'
FROM app.payment_checkout_attempts WHERE provider_id IS NOT NULL AND provider_status<>'canceled'
ON CONFLICT(shop_id,kind,object_id) DO NOTHING"""

FUNCTIONS = {
    RECEIVE: r"""CREATE FUNCTION platform.payment_reconciliation_receive(
      p_shop text,p_event text,p_object text
    ) RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE shop platform.payment_checkout_test_shops%ROWTYPE; moment timestamptz:=clock_timestamp();
    BEGIN
      IF current_database()<>'asm_test' OR coalesce(current_setting('asm.actor_kind',true),'')<>''
        OR p_object IS NULL OR p_object !~ '^[a-zA-Z0-9_-]{1,64}$'
        OR p_event IS NULL OR p_event NOT IN (
          'payment.waiting_for_capture','payment.succeeded','payment.canceled','refund.succeeded'
        ) THEN RETURN false; END IF;
      SELECT * INTO shop FROM platform.payment_checkout_test_shops WHERE shop_id=p_shop;
      IF NOT FOUND THEN RETURN false; END IF;
      INSERT INTO platform.payment_reconciliation_inbox AS q(
        workspace_id,business_id,shop_id,kind,object_id,notified_event,notified_at,available_at,deadline
      ) VALUES(
        shop.workspace_id,shop.business_id,shop.shop_id,
        CASE WHEN p_event='refund.succeeded' THEN 'REFUND' ELSE 'PAYMENT' END,
        p_object,p_event,moment,moment,moment+interval '24 hours'
      )
      ON CONFLICT(shop_id,kind,object_id) DO UPDATE SET
        notified_event=EXCLUDED.notified_event,notified_at=EXCLUDED.notified_at,
        available_at=CASE WHEN q.status='DONE' THEN q.available_at ELSE EXCLUDED.available_at END,
        status=CASE WHEN q.status IN ('LEASED','DONE') THEN q.status ELSE 'READY' END,
        attempts=CASE WHEN q.status IN ('REVIEW','IGNORED') THEN 0 ELSE q.attempts END,
        deadline=CASE WHEN q.status IN ('REVIEW','IGNORED') THEN EXCLUDED.deadline ELSE q.deadline END,
        reason=CASE WHEN q.status IN ('REVIEW','IGNORED') THEN NULL ELSE q.reason END
      WHERE q.notified_event IS NULL
        OR (q.notified_event='payment.waiting_for_capture' AND p_event IN ('payment.canceled','payment.succeeded'))
        OR (q.notified_event='payment.canceled' AND p_event='payment.succeeded');
      RETURN true;
    END $$""",
    SEED: r"""CREATE FUNCTION platform.payment_reconciliation_seed()
    RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
    BEGIN
      IF NEW.provider_id IS NOT NULL AND NEW.provider_status<>'canceled' THEN
        INSERT INTO platform.payment_reconciliation_inbox(
          workspace_id,business_id,shop_id,kind,object_id,attempt_id,available_at,deadline
        ) VALUES(
          NEW.workspace_id,NEW.business_id,NEW.shop_id,'PAYMENT',NEW.provider_id,NEW.id,
          clock_timestamp()+interval '30 seconds',clock_timestamp()+interval '24 hours'
        )
        ON CONFLICT(shop_id,kind,object_id) DO NOTHING;
      END IF;
      RETURN NEW;
    END $$""",
    CLAIM: r"""CREATE FUNCTION platform.payment_reconciliation_claim(p_shops jsonb)
    RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE q platform.payment_reconciliation_inbox%ROWTYPE; moment timestamptz:=clock_timestamp();
      verified_shops text[];
    BEGIN
      IF current_database()<>'asm_test' OR coalesce(current_setting('asm.actor_kind',true),'')<>''
        OR jsonb_typeof(p_shops) IS DISTINCT FROM 'array' THEN RETURN NULL; END IF;
      -- Shop IDs are unique in the saved TEST bindings. The Inbox references that binding.
      SELECT array_agg(binding.shop_id) INTO verified_shops
      FROM platform.payment_checkout_test_shops binding
      JOIN jsonb_to_recordset(p_shops) AS configured(workspace_id uuid,business_id uuid,shop_id text)
        USING(workspace_id,business_id,shop_id);
      IF verified_shops IS NULL THEN RETURN NULL; END IF;
      WITH exhausted AS (
        SELECT id FROM platform.payment_reconciliation_inbox
        WHERE shop_id=ANY(verified_shops)
          AND (status='READY' OR (status='LEASED' AND lease_until<=moment))
          AND attempts>0 AND (attempts>=6 OR (status='READY' AND deadline<=moment))
        ORDER BY available_at,id LIMIT 32 FOR UPDATE SKIP LOCKED
      )
      UPDATE platform.payment_reconciliation_inbox inbox SET
        status='REVIEW',reason=coalesce(inbox.reason,'GET_UNAVAILABLE'),lease_token=NULL,lease_until=NULL
      FROM exhausted WHERE inbox.id=exhausted.id;

      -- An expired lease has no durable GET result. Reclaim it within the
      -- remaining attempt budget even after the normal retry deadline.
      -- Untouched rows, including REVIEW from the former sweep, get a first lookup.
      SELECT * INTO q FROM platform.payment_reconciliation_inbox
      WHERE shop_id=ANY(verified_shops) AND attempts<6
        AND (
          (status='READY' AND available_at<=moment AND (attempts=0 OR deadline>moment))
          OR (status='LEASED' AND lease_until<=moment)
          OR (status='REVIEW' AND attempts=0 AND reason='GET_UNAVAILABLE')
        )
      ORDER BY available_at,id LIMIT 1 FOR UPDATE SKIP LOCKED;
      IF NOT FOUND THEN RETURN NULL; END IF;
      UPDATE platform.payment_reconciliation_inbox SET status='LEASED',attempts=attempts+1,
        deadline=CASE WHEN q.attempts=0 AND q.deadline<=moment
          THEN moment+interval '24 hours' ELSE q.deadline END,
        lease_token=gen_random_uuid(),lease_until=clock_timestamp()+interval '30 seconds'
      WHERE id=q.id RETURNING * INTO q;
      RETURN jsonb_build_object(
        'id',q.id,'lease_token',q.lease_token,'workspace_id',q.workspace_id,'business_id',q.business_id,
        'shop_id',q.shop_id,'kind',q.kind,'object_id',q.object_id
      );
    END $$""",
    RETRY: r"""CREATE FUNCTION platform.payment_reconciliation_retry(
      q platform.payment_reconciliation_inbox,p_reason text
    ) RETURNS text LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
    DECLARE moment timestamptz:=clock_timestamp(); next_status text;
    BEGIN
      IF q.lease_until<=moment THEN RETURN 'STALE'; END IF;
      next_status:=CASE WHEN q.attempts<6 AND q.deadline>moment THEN 'READY' ELSE 'REVIEW' END;
      UPDATE platform.payment_reconciliation_inbox SET
        status=next_status,reason=p_reason,attempt_id=q.attempt_id,lease_token=NULL,lease_until=NULL,
        available_at=CASE
          WHEN q.notified_at>q.lease_until-interval '30 seconds' THEN moment
          WHEN p_reason='UNCONFIRMED_PAYMENT' THEN least(q.deadline,
            moment+make_interval(mins=>power(3,q.attempts-1)::integer))
          ELSE least(q.deadline,moment+make_interval(secs=>10*power(2,q.attempts-1)))
        END
      WHERE id=q.id;
      RETURN next_status;
    END $$""",
    FINISH: r"""CREATE FUNCTION platform.payment_reconciliation_finish(
      p_id uuid,p_claim uuid,p_object jsonb
    ) RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE q platform.payment_reconciliation_inbox%ROWTYPE;
      a app.payment_checkout_attempts%ROWTYPE;
      original app.payment_movements%ROWTYPE;
      metadata_attempt uuid; binding_conflict boolean; problem text;
      prior_refunds numeric; amount bigint; currency_code text; provider_status text;
      next_status text:='REVIEW'; movement_credit boolean;
    BEGIN
      IF current_database()<>'asm_test' OR coalesce(current_setting('asm.actor_kind',true),'')<>''
        OR p_id IS NULL OR p_claim IS NULL THEN RETURN 'STALE'; END IF;
      SELECT * INTO q FROM platform.payment_reconciliation_inbox
      WHERE id=p_id AND status='LEASED' AND lease_token=p_claim FOR UPDATE;
      IF NOT FOUND OR q.lease_until<=clock_timestamp() THEN RETURN 'STALE'; END IF;
      IF p_object IS NULL THEN RETURN platform.payment_reconciliation_retry(q,'GET_UNAVAILABLE'); END IF;

      provider_status:=p_object->>'status';
      IF q.kind='PAYMENT' THEN
        SELECT * INTO a FROM app.payment_checkout_attempts
        WHERE (workspace_id,business_id,shop_id,provider_id)=(q.workspace_id,q.business_id,q.shop_id,q.object_id)
          AND first_request_at IS NOT NULL;
        IF p_object->>'attempt_id' ~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$' THEN
          metadata_attempt:=(p_object->>'attempt_id')::uuid;
        END IF;
        binding_conflict:=a.id IS NOT NULL AND metadata_attempt IS NOT NULL AND a.id<>metadata_attempt;
        IF a.id IS NULL AND metadata_attempt IS NOT NULL THEN
          SELECT * INTO a FROM app.payment_checkout_attempts
          WHERE (workspace_id,business_id,shop_id,id)=(q.workspace_id,q.business_id,q.shop_id,metadata_attempt)
            AND first_request_at IS NOT NULL;
        END IF;
        IF a.id IS NOT NULL THEN q.attempt_id:=a.id; END IF;
      END IF;

      IF jsonb_typeof(p_object)<>'object' THEN problem:='INVALID_OBJECT';
      ELSIF p_object->>'id' IS DISTINCT FROM q.object_id THEN problem:='ID_MISMATCH';
      ELSIF q.kind='PAYMENT' AND p_object->>'shop_id' IS DISTINCT FROM q.shop_id THEN problem:='MERCHANT_MISMATCH';
      ELSIF q.kind='PAYMENT' AND p_object->'test' IS DISTINCT FROM 'true'::jsonb THEN problem:='MODE_MISMATCH';
      ELSIF provider_status='canceled' THEN next_status:='IGNORED';
      ELSIF provider_status IN ('pending','waiting_for_capture') THEN
        RETURN platform.payment_reconciliation_retry(q,'UNCONFIRMED_PAYMENT');
      ELSIF provider_status IS DISTINCT FROM 'succeeded' THEN problem:='INVALID_OBJECT';
      ELSIF q.kind='PAYMENT' AND p_object->'paid' IS DISTINCT FROM 'true'::jsonb THEN problem:='UNCONFIRMED_PAYMENT';
      ELSIF coalesce(p_object->>'amount_minor','') !~ '^[1-9][0-9]{0,12}$'
        OR coalesce(p_object->>'currency','') !~ '^[A-Z]{3}$' THEN problem:='INVALID_OBJECT';
      ELSE
        amount:=(p_object->>'amount_minor')::bigint;
        currency_code:=p_object->>'currency';
        IF q.kind='PAYMENT' THEN
          IF binding_conflict THEN problem:='BINDING_CONFLICT';
          ELSIF a.id IS NULL THEN problem:='UNBOUND_PAYMENT';
          ELSE
            problem:=CASE WHEN currency_code<>a.currency THEN 'CURRENCY_MISMATCH'
              WHEN amount<>a.amount_minor THEN 'AMOUNT_MISMATCH' END;
            movement_credit:=problem IS NULL;
            next_status:='DONE';
          END IF;
        ELSIF coalesce(p_object->>'payment_id','') !~ '^[a-zA-Z0-9_-]{1,64}$' THEN
          problem:='INVALID_OBJECT';
        ELSE
          SELECT * INTO original FROM app.payment_movements
          WHERE (workspace_id,business_id,shop_id,provider,test,kind,provider_id)
            =(q.workspace_id,q.business_id,q.shop_id,'YOOKASSA',true,'PAYMENT',p_object->>'payment_id')
          FOR UPDATE;
          IF NOT FOUND THEN
            IF q.lease_until<=clock_timestamp() THEN RETURN 'STALE'; END IF;
            INSERT INTO platform.payment_reconciliation_inbox AS pending(
              workspace_id,business_id,shop_id,kind,object_id,available_at,deadline
            ) VALUES(
              q.workspace_id,q.business_id,q.shop_id,'PAYMENT',p_object->>'payment_id',clock_timestamp(),q.deadline
            ) ON CONFLICT(shop_id,kind,object_id) DO UPDATE SET
              available_at=least(pending.available_at,EXCLUDED.available_at)
            WHERE pending.status='READY' AND pending.attempts=0;
            RETURN platform.payment_reconciliation_retry(q,'PAYMENT_UNVERIFIED');
          END IF;
          q.attempt_id:=original.attempt_id;
          SELECT coalesce(sum(m.amount_minor),0) INTO prior_refunds FROM app.payment_movements m
          WHERE (m.workspace_id,m.business_id,m.payment_movement_id)=(q.workspace_id,q.business_id,original.id)
            AND m.kind='REFUND' AND m.currency=original.currency AND m.reason IS NULL;
          problem:=CASE WHEN currency_code<>original.currency THEN 'CURRENCY_MISMATCH'
            WHEN prior_refunds+amount>original.amount_minor THEN 'REFUND_MISMATCH' END;
          movement_credit:=original.credited AND problem IS NULL;
          next_status:='DONE';
        END IF;
      END IF;

      IF q.lease_until<=clock_timestamp() THEN RETURN 'STALE'; END IF;
      IF next_status='DONE' THEN
        INSERT INTO app.payment_movements(
          workspace_id,business_id,shop_id,kind,provider_id,attempt_id,payment_movement_id,
          amount_minor,currency,credited,reason,verified_at
        ) VALUES(
          q.workspace_id,q.business_id,q.shop_id,q.kind,q.object_id,q.attempt_id,original.id,
          amount,currency_code,movement_credit,problem,clock_timestamp()
        ) ON CONFLICT(provider,shop_id,test,kind,provider_id) DO NOTHING;
      END IF;
      UPDATE platform.payment_reconciliation_inbox SET
        status=next_status,reason=problem,attempt_id=q.attempt_id,lease_token=NULL,lease_until=NULL,
        observed_amount_minor=amount,observed_currency=currency_code
      WHERE id=q.id;
      RETURN next_status;
    END $$""",
    VIEW: r"""CREATE FUNCTION platform.payment_reconciliation_view(o app.payment_obligations)
    RETURNS jsonb LANGUAGE plpgsql STABLE SET search_path=pg_catalog,pg_temp AS $$
    DECLARE received numeric; refunded numeric; credited numeric; overpaid numeric;
      discrepancy text; checking boolean; unknown_payment boolean; payment_status text;
      json_limit constant numeric:=9007199254740991;
    BEGIN
      SELECT
        coalesce(sum(m.amount_minor) FILTER(WHERE m.kind='PAYMENT' AND m.currency=o.currency),0),
        coalesce(sum(m.amount_minor) FILTER(WHERE m.kind='REFUND' AND m.currency=o.currency),0),
        greatest(coalesce(sum(
          CASE WHEN m.kind='PAYMENT' THEN m.amount_minor ELSE -m.amount_minor END
        ) FILTER(WHERE m.credited),0),0)
      INTO received,refunded,credited
      FROM app.payment_checkout_attempts a JOIN app.payment_movements m
        ON (m.workspace_id,m.business_id,m.attempt_id)=(a.workspace_id,a.business_id,a.id)
      WHERE (a.workspace_id,a.business_id,a.obligation_id)=(o.workspace_id,o.business_id,o.id);

      SELECT q.reason INTO discrepancy
      FROM app.payment_checkout_attempts a JOIN platform.payment_reconciliation_inbox q
        ON (q.workspace_id,q.business_id,q.shop_id)=(a.workspace_id,a.business_id,a.shop_id)
        AND (q.attempt_id=a.id OR (q.kind='PAYMENT' AND q.object_id=a.provider_id))
      WHERE (a.workspace_id,a.business_id,a.obligation_id)=(o.workspace_id,o.business_id,o.id)
        AND q.status IN ('DONE','REVIEW') AND q.reason IS NOT NULL
      ORDER BY q.id DESC LIMIT 1;

      SELECT EXISTS(
        SELECT 1 FROM app.payment_checkout_attempts a JOIN platform.payment_reconciliation_inbox q
          ON (q.workspace_id,q.business_id,q.shop_id)=(a.workspace_id,a.business_id,a.shop_id)
          AND (q.attempt_id=a.id OR (q.kind='PAYMENT' AND q.object_id=a.provider_id))
        WHERE (a.workspace_id,a.business_id,a.obligation_id)=(o.workspace_id,o.business_id,o.id)
          AND q.status IN ('READY','LEASED') AND q.notified_at IS NOT NULL
      ), EXISTS(
        SELECT 1 FROM app.payment_checkout_attempts a
        WHERE (a.workspace_id,a.business_id,a.obligation_id)=(o.workspace_id,o.business_id,o.id)
          AND a.status='UNKNOWN' AND NOT EXISTS(
            SELECT 1 FROM app.payment_movements m WHERE (m.workspace_id,m.business_id,m.attempt_id,m.kind)
              =(a.workspace_id,a.business_id,a.id,'PAYMENT')
          )
      ) INTO checking,unknown_payment;

      overpaid:=greatest(received-refunded-o.amount_minor,0);
      IF greatest(received,refunded,credited)>json_limit THEN
        discrepancy:='TOTAL_OUT_OF_RANGE'; payment_status:='REVIEW';
      ELSE
        discrepancy:=coalesce(discrepancy,
          CASE WHEN unknown_payment THEN 'UNKNOWN_PAYMENT' WHEN overpaid>0 THEN 'OVERPAYMENT' END);
        payment_status:=CASE
          WHEN credited>=o.amount_minor THEN 'PAID'
          WHEN discrepancy IS NOT NULL THEN 'REVIEW'
          WHEN checking THEN 'CHECKING'
          ELSE 'UNPAID' END;
      END IF;
      RETURN jsonb_build_object(
        'status',payment_status,'received_minor',least(received,json_limit),
        'credited_minor',least(credited,json_limit),'overpaid_minor',least(overpaid,json_limit),
        'refunded_minor',least(refunded,json_limit),'payment_review',discrepancy
      );
    END $$""",
    REVIEWS_OWNER: r"""CREATE FUNCTION platform.payment_reconciliation_reviews_owner(
      p_business uuid,p_before uuid
    ) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
    DECLARE ws uuid:=platform.scheduling_owner_scope(p_business,'schedule');
    BEGIN
      RETURN (
        WITH page AS MATERIALIZED (
          SELECT q.id,q.observed_amount_minor,q.observed_currency,q.reason
          FROM platform.payment_reconciliation_inbox q
          WHERE (q.workspace_id,q.business_id)=(ws,p_business)
            AND q.kind='PAYMENT' AND q.status='REVIEW' AND q.reason='UNBOUND_PAYMENT'
            AND q.attempt_id IS NULL AND q.observed_amount_minor IS NOT NULL AND q.observed_currency IS NOT NULL
            AND (p_before IS NULL OR q.id<p_before)
          ORDER BY q.id DESC LIMIT 51
        )
        SELECT jsonb_build_object(
          'items',coalesce((
            SELECT jsonb_agg(jsonb_build_object(
              'id',id,'amount_minor',observed_amount_minor,'currency',observed_currency,'reason',reason
            ) ORDER BY id DESC)
            FROM (SELECT * FROM page ORDER BY id DESC LIMIT 50) shown
          ),'[]'::jsonb),
          'next_cursor',CASE WHEN count(*)>50 THEN (array_agg(id ORDER BY id DESC))[50] END
        )
        FROM page
      );
    END $$""",
}

RUNTIME = (RECEIVE, CLAIM, FINISH, REVIEWS_OWNER)


def prior_sql():
    scripts = op.get_context().script
    if scripts is None:
        from pathlib import Path

        from alembic.script import ScriptDirectory

        scripts = ScriptDirectory(str(Path(__file__).resolve().parents[1]))
    checkout = scripts.get_revision(down_revision).module
    obligation, quotes, scheduling, delivery = checkout.dependencies()
    _, changed = checkout.command_changes(obligation, scheduling, delivery)
    installed_profile, callers, _ = checkout.schema_sql(
        obligation, quotes, scheduling, changed | checkout.FUNCTIONS, checkout.RUNTIME
    )
    caller_names = scheduling.dependencies()[3].PROFILE_CALLERS
    return (
        checkout,
        changed[checkout.SCOPED],
        installed_profile,
        dict(zip(caller_names, callers, strict=True)),
    )


def scoped_sql(checkout, prior):
    changed = checkout.replace(
        prior,
        "'id',obligation.id,'status','UNPAID','quote_version'",
        "'id',obligation.id,'quote_version'",
    )
    return checkout.replace(
        changed,
        "'rounding_version',obligation.rounding_version) END);",
        "'rounding_version',obligation.rounding_version)||platform.payment_reconciliation_view(obligation) END);",
    ).replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)


def schema_sql(checkout, prior_profile, prior_callers, scoped):
    callers = {
        name: sql.replace(checkout.PROFILE, PROFILE).replace("'0039'", "'0040'")
        for name, sql in prior_callers.items()
    }
    definitions = FUNCTIONS | {checkout.SCOPED: scoped, checkout.PROFILE: prior_profile} | callers
    profile = prior_profile.replace(checkout.PROFILE, PROFILE)
    additions = []
    for signature, sql in definitions.items():
        header, body, _ = sql.split("$$")
        current = re.search(r"\('" + re.escape(signature) + r"',[a-f0-9'\w,]+\),", profile)
        execute = signature in RUNTIME or (
            current is not None and current.group().endswith(",true),")
        )
        if current:
            profile = profile[: current.start()] + profile[current.end() :]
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
    extra = len(FUNCTIONS) + 1
    profile = (
        profile.replace(" AS (VALUES ", " AS (VALUES " + ",\n".join(additions) + ",\n", 1)
        .replace(
            "columns_expected(table_name,column_names) AS (VALUES ",
            "columns_expected(table_name,column_names) AS (VALUES " + ",\n".join(columns) + ",\n",
        )
        .replace("FROM functions)=470", f"FROM functions)={470 + extra}")
        .replace("FROM expected)=469", f"FROM expected)={469 + extra}")
        .replace("FROM tables)=104", "FROM tables)=106")
        .replace("FROM columns_expected)=104", "FROM columns_expected)=106")
        .replace(
            "AND NOT EXISTS(SELECT 1 FROM tables WHERE name IN (",
            "AND NOT EXISTS(SELECT 1 FROM tables WHERE name IN ("
            + ",".join(repr(table) for table in TABLES)
            + ",",
        )
        .replace("'0039'", "'0040'")
        .replace(checkout.NONFUNCTION, NONFUNCTION)
    )
    return profile, callers


def upgrade():
    checkout, prior_scoped, prior_profile, prior_callers = prior_sql()
    scoped = scoped_sql(checkout, prior_scoped)
    profile, callers = schema_sql(checkout, prior_profile, prior_callers, scoped)
    for table, ddl in TABLES.items():
        op.execute(ddl)
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY reconciliation_migrator ON {table} TO asm_migrator USING(true) WITH CHECK(true)"
        )
        op.execute(f"REVOKE ALL ON {table} FROM PUBLIC,asm_runtime")
    for sql in INDEXES:
        op.execute(sql)
    for signature, sql in FUNCTIONS.items():
        op.execute(sql)
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC,asm_runtime")
    for signature in RUNTIME:
        op.execute(f"GRANT EXECUTE ON FUNCTION {signature} TO asm_runtime")
    op.execute("""CREATE TRIGGER payment_reconciliation_seed
      AFTER INSERT OR UPDATE OF provider_id ON app.payment_checkout_attempts
      FOR EACH ROW EXECUTE FUNCTION platform.payment_reconciliation_seed()""")
    op.execute(f"DO $$ BEGIN\n{SEED_KNOWN};\nEND $$")
    op.execute(scoped)
    for sql in callers.values():
        op.execute(sql)
    op.execute(profile)
    op.execute(f"REVOKE ALL ON FUNCTION {PROFILE} FROM PUBLIC,asm_runtime")


def downgrade():
    checkout, prior_scoped, _, prior_callers = prior_sql()
    op.execute(f"LOCK TABLE {INBOX},{MOVEMENTS} IN ACCESS EXCLUSIVE MODE")
    op.execute("""DO $$ BEGIN
      IF EXISTS(SELECT 1 FROM app.payment_movements)
        OR EXISTS(SELECT 1 FROM platform.payment_reconciliation_inbox
          WHERE notified_at IS NOT NULL OR attempts>0)
        THEN RAISE EXCEPTION 'PAYMENT_RECONCILIATION_DURABLE_DATA' USING ERRCODE='55000';
      END IF;
    END $$""")
    for sql in prior_callers.values():
        op.execute(sql)
    op.execute(prior_scoped.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1))
    op.execute(f"DROP FUNCTION {PROFILE}")
    op.execute("DROP TRIGGER payment_reconciliation_seed ON app.payment_checkout_attempts")
    for signature in reversed(FUNCTIONS):
        op.execute(f"DROP FUNCTION {signature}")
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE {table}")
