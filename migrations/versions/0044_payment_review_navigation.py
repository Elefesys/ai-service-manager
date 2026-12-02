"""Expose linked overpayments and uncertain refunds in the owner review queue."""

import hashlib
import re

from alembic import op

revision = "0044"
down_revision = "0043"
branch_labels = None
depends_on = None

PROFILE = "platform.payment_review_schema_profile()"
REVIEWS = "platform.payment_reconciliation_reviews_owner(uuid,uuid)"

REVIEWS_SQL = r"""CREATE OR REPLACE FUNCTION platform.payment_reconciliation_reviews_owner(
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
        ), paid AS (
          SELECT r.id,r.obligation_id,r.hold_id,r.issue,platform.quote_timestamp(s.visit_start) AS visit_start,
            f.timezone,o.currency,least(totals.received,9007199254740991) AS amount_minor,
            least(greatest(totals.received-totals.refunded-o.amount_minor,0),9007199254740991) AS overpaid_minor
          FROM platform.paid_hold_results r
          JOIN app.payment_obligations o
            ON (o.workspace_id,o.business_id,o.id)=(r.workspace_id,r.business_id,r.obligation_id)
          JOIN app.reservation_holds h ON (h.workspace_id,h.business_id,h.id)=(r.workspace_id,r.business_id,r.hold_id)
          JOIN app.availability_options s ON (s.workspace_id,s.business_id,s.id)=(h.workspace_id,h.business_id,h.option_id)
          JOIN app.availability_offers f ON (f.workspace_id,f.business_id,f.id)=(s.workspace_id,s.business_id,s.offer_id)
          CROSS JOIN LATERAL platform.payment_activity_totals(r.workspace_id,r.business_id,r.obligation_id,r.hold_id) totals
          WHERE (r.workspace_id,r.business_id)=(ws,p_business) AND (p_before IS NULL OR r.id<p_before)
            AND totals.received>0 AND (r.issue IS NOT NULL OR totals.received-totals.refunded>o.amount_minor)
          ORDER BY r.id DESC LIMIT 51
        ), late AS (
          SELECT id,jsonb_build_object('id',id,'amount_minor',amount_minor,'overpaid_minor',overpaid_minor,
            'currency',currency,'reason','PAID_HOLD_NOT_CONFIRMED','booking_issue',issue,'hold_id',hold_id,
            'visit_start',visit_start,'timezone',timezone) AS value
          FROM paid WHERE issue IS NOT NULL
        ), refunds AS (
          SELECT d.id,a.obligation_id,a.hold_id,d.amount_minor,m.currency
          FROM platform.payment_refund_intents d
          JOIN app.payment_movements m
            ON (m.workspace_id,m.business_id,m.id,m.shop_id,m.kind,m.currency)
              =(d.workspace_id,d.business_id,d.payment_movement_id,d.shop_id,'PAYMENT','RUB')
          JOIN app.payment_checkout_attempts a
            ON (a.workspace_id,a.business_id,a.id,a.shop_id)=(m.workspace_id,m.business_id,m.attempt_id,m.shop_id)
          WHERE (d.workspace_id,d.business_id,d.status)=(ws,p_business,'UNKNOWN')
            AND (p_before IS NULL OR d.id<p_before)
          ORDER BY d.id DESC LIMIT 51
        ), linked AS (
          SELECT id,obligation_id,hold_id,amount_minor,currency,'OVERPAYMENT' AS reason,
            jsonb_build_object('overpaid_minor',overpaid_minor) AS extra
          FROM paid WHERE issue IS NULL
          UNION ALL
          SELECT id,obligation_id,hold_id,amount_minor,currency,'REFUND_UNKNOWN','{}'::jsonb
          FROM refunds
        ), work AS (
          SELECT l.id,jsonb_build_object('id',l.id,'reason',l.reason,'amount_minor',l.amount_minor,'currency',l.currency,
            'scope',jsonb_build_object('workspace_id',o.workspace_id,'business_id',o.business_id,
              'conversation_id',q.conversation_id,'request_id',q.request_id,'client_id',q.client_id,
              'quote_id',o.quote_id,'order_id',o.order_id,'session_id',o.session_id,
              'hold_id',h.id,'allocation_id',h.allocation_id))||l.extra AS value
          FROM linked l JOIN app.payment_obligations o
            ON (o.workspace_id,o.business_id,o.id)=(ws,p_business,l.obligation_id)
          JOIN app.quotes q ON (q.workspace_id,q.business_id,q.id)=(o.workspace_id,o.business_id,o.quote_id)
          JOIN app.reservation_holds h
            ON (h.workspace_id,h.business_id,h.session_id,h.id)=(o.workspace_id,o.business_id,o.session_id,l.hold_id)
        ), page AS MATERIALIZED (
          SELECT * FROM (SELECT * FROM unbound UNION ALL SELECT * FROM late UNION ALL SELECT * FROM work) reviews
          ORDER BY id DESC LIMIT 51
        )
        SELECT jsonb_build_object(
          'items',coalesce((
            SELECT jsonb_agg(value ORDER BY id DESC) FROM (SELECT * FROM page ORDER BY id DESC LIMIT 50) shown
          ),'[]'::jsonb),
          'next_cursor',CASE WHEN count(*)>50 THEN (array_agg(id ORDER BY id DESC))[50] END
        )
        FROM page
      );
    END $$"""


def dependencies():
    from pathlib import Path

    from alembic.script import ScriptDirectory

    scripts = op.get_context().script or ScriptDirectory(str(Path(__file__).resolve().parents[1]))
    prior = scripts.get_revision(down_revision).module
    payments, recon, checkout, profile, callers = prior.dependencies()
    _, changed = prior.provider_admission(payments, checkout)
    _, changed[recon.FINISH] = prior.capture_reconciliation(payments, recon, checkout)
    _, changed[payments.REFUND_OBSERVE] = prior.refund_timing(payments, checkout)
    profile, callers = prior.schema_sql(payments, profile, callers, prior.FUNCTIONS | changed)
    paid = scripts.get_revision(payments.down_revision).module
    _, payment_functions = payments.changed_functions(paid, recon, checkout)
    return prior, profile, callers, payment_functions[REVIEWS]


def schema_sql(prior, profile, callers):
    new_callers = {
        name: sql.replace(prior.PROFILE, PROFILE).replace("'0043'", "'0044'")
        for name, sql in callers.items()
    }
    additions = []
    for signature, sql in ({REVIEWS: REVIEWS_SQL, prior.PROFILE: profile} | new_callers).items():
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
    profile = (
        profile.replace(prior.PROFILE, PROFILE, 1)
        .replace(" AS (VALUES ", " AS (VALUES " + ",\n".join(additions) + ",\n", 1)
        .replace("FROM functions)=508", "FROM functions)=509")
        .replace("FROM expected)=507", "FROM expected)=508")
        .replace("'0043'", "'0044'")
    )
    return profile, new_callers


def upgrade():
    prior, profile, callers, _ = dependencies()
    new_profile, new_callers = schema_sql(prior, profile, callers)
    op.execute(REVIEWS_SQL)
    for sql in new_callers.values():
        op.execute(sql)
    op.execute(new_profile)
    op.execute(f"REVOKE ALL ON FUNCTION {PROFILE} FROM PUBLIC,asm_runtime")


def downgrade():
    _, _, callers, reviews = dependencies()
    op.execute(reviews)
    for sql in callers.values():
        op.execute(sql)
    op.execute(f"DROP FUNCTION {PROFILE}")
