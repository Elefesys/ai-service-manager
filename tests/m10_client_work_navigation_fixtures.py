"""Synthetic U2 through existing scheduling, payment and decision fixtures."""

import asyncio
import json
import sys
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

from m8_fiscal_fixtures import seed_fiscal_profile
from m8_payment_checkout_fixtures import SHOP
from m8_payment_obligation_fixtures import accept_terms, fixed_price, get_path
from m9_3_reminder_route_fixtures import shop
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from test_auth_postgres import LOGIN
from test_m3_1_native_context_postgres import claim_job, scalar
from test_m5_intake_postgres import application, next_turn, summary
from test_m6_pricing_postgres import draft_for_size
from test_m6_service_requests_api_postgres import route
from test_m6_service_requests_postgres import create_body
from test_m7_scheduling_holds_postgres import offer, owner_get
from test_m7_scheduling_owner_day_postgres import conflicts_route, day_route, shorten_hold_fixture
from test_m7_scheduling_reschedule_postgres import initial_appointment, owner_booking
from test_m8_fiscal_owner_postgres import receipt_for
from test_m8_paid_hold_postgres import pair_drain, reviews, start_checkout
from test_m8_payment_reconciliation_postgres import ReconciliationWire, card, notify, worker_for
from test_m9_owner_decision_wait_postgres import prepare_works
from test_tenancy_postgres import BA2, BB, UA, B


async def counters(h, provider, worker):
    stored = await scalar(
        h,
        """SELECT jsonb_build_object(
            'outbox', (SELECT count(*) FROM app.outbox_events),
            'sent', (SELECT count(*) FROM app.outbox_events WHERE status='SENT'),
            'movements', (SELECT count(*) FROM app.payment_movements),
            'receipts', (SELECT count(*) FROM platform.fiscal_receipt_obligations),
            'appointments', (SELECT count(*) FROM app.appointments),
            'checkout', (SELECT count(*) FROM app.payment_checkout_attempts))""",
    )
    return stored | shop(provider) | {"controlled_sends": len(worker.adapter.delivered)}


def browser_work(work):
    return work.proof() | {
        "conversation_id": work.selection.conversation_id,
        "client_id": work.selection.client_id,
        "bookingPath": work.booking_url(),
        "quotePath": work.url + "/quote",
        "quoteCode": work.agreement["quote"]["code"],
    }


async def growing_work(h, auth, token):
    conversation, dialogue, model, delivery, first = await draft_for_size(h, auth, token, "20 mm")
    await dialogue.execute(await claim_job(h, delivery["send_job_id"]))
    model.values = {
        "idea": "bird",
        "placement": "shoulder",
        "approximate_size": "21 mm",
        "style": "linework",
    }
    model.switch = True
    _, delivery = await next_turn(h, dialogue, "Separate bird shoulder, 21 mm, linework")
    await dialogue.execute(await claim_job(h, delivery["send_job_id"]))
    return {
        "conversation_id": str(conversation),
        "first": first,
        "path": route(conversation),
        "second": create_body(await summary(h, conversation)),
    }


@asynccontextmanager
async def client_work(h, auth, payment_webhook):
    """B's provider settles after A takes B's expired 16:00 slot."""
    webhook, _ = payment_webhook
    provider = ReconciliationWire()
    await seed_fiscal_profile(h)
    token, b, hold, day, _, adapter = await start_checkout(h, auth, provider)
    try:
        a = await accept_terms(h, auth, token, "NONE", fixed_price(400_000))
        assert a.selection.client_id != b.selection.client_id
        deadline = await shorten_hold_fixture(h, hold, seconds=-0.001)
        issued = await offer(h, a, day, "u2-a-offer")
        appointment, _ = await initial_appointment(h, a, issued, "16:00", "u2-a-choice")
        a_before = await owner_booking(auth, a)
        payment = provider.paid()
        assert await notify(webhook, payment["id"]) == 200
        worker = await worker_for(h, adapter)
        worker.fiscal_receipts = True
        assert await pair_drain(h, worker) == []
        b_before = await owner_booking(auth, b)
        payment_view = await card(auth, b, hold.hold_id)
        assert payment_view["hold_status"] == "EXPIRED"
        assert payment_view["obligation"]["received_minor"] == 50_000
        assert datetime.fromisoformat(payment_view["expires_at"]) == deadline
        (late,) = (await reviews(auth, b))["items"]
        assert (late["booking_issue"], late["hold_id"]) == ("HOLD_EXPIRED", hold.hold_id)
        receipt = await receipt_for(auth, b, hold)
        assert (receipt["kind"], receipt["amount_minor"], receipt["status"]) == (
            "PREPAYMENT",
            50_000,
            "REQUIRED",
        )
        unbound_id = str(uuid4())
        provider.objects[unbound_id] = {
            "id": unbound_id,
            "status": "succeeded",
            "paid": True,
            "test": True,
            "recipient": {"account_id": SHOP.shop_id},
            "amount": {"value": "250.00", "currency": "RUB"},
        }
        assert await notify(webhook, unbound_id) == 200
        assert await worker.reconciliation.run_once()
        (unbound,) = [
            row for row in (await reviews(auth, b))["items"] if row["reason"] == "UNBOUND_PAYMENT"
        ]
        calendar = await owner_get(auth, day_route(day.isoformat()))
        (entry,) = calendar["entries"]
        assert entry["selection"]["request_id"] == a.selection.request_id
        assert entry["booking"]["appointment_id"] == appointment.appointment_id
        (original_hold,) = (await owner_get(auth, conflicts_route(hold_id=hold.hold_id)))["entries"]
        assert original_hold["work_label"] == entry["work_label"]
        _, _, approval, expiring, *_ = await prepare_works(h, auth, enable=False, token=token)
        growing = await growing_work(h, auth, token)
        growing_on_refresh = await growing_work(h, auth, token)
        _, _, _, _, handoff = await application(h, {"idea": "flower"}, category="COVER_UP")
        escalation = await owner_get(
            auth,
            f"/api/v1/workspaces/{a.selection.workspace_id}/escalations/{handoff['escalation_id']}",
        )
        assert escalation["status"] == "PENDING" and escalation["can_resolve"]
        fixture = {
            "login": LOGIN,
            "workspace": a.selection.workspace_id,
            "actor": str(UA),
            "business": a.selection.business_id,
            "otherBusiness": str(BA2),
            "foreignWorkspace": str(B),
            "foreignBusiness": str(BB),
            "date": day.isoformat(),
            "workLabel": entry["work_label"],
            "a": browser_work(a) | {"appointment": appointment.appointment_id},
            "b": browser_work(b)
            | {
                "hold": hold.hold_id,
                "deadline": payment_view["expires_at"],
                "paymentPath": get_path(b, hold.hold_id),
            },
            "review": late["id"],
            "unbound": unbound["id"],
            "receipt": receipt["id"],
            "approval": approval,
            "expiring": expiring,
            "growing": growing,
            "growingOnRefresh": growing_on_refresh,
            "escalation": {
                "id": escalation["escalation_id"],
                "conversation_id": escalation["conversation_id"],
                "client_id": escalation["client_id"],
            },
        }
        yield SimpleNamespace(fixture=fixture, provider=provider, worker=worker)
        assert await owner_booking(auth, a) == a_before
        assert await owner_booking(auth, b) == b_before
        assert await card(auth, b, hold.hold_id) == payment_view
        assert await receipt_for(auth, b, hold) == receipt
    finally:
        await adapter.aclose()


async def change_fixture(path, action):
    from scripts.m1_3_browser_fixture import guard, target

    fixture = json.loads(path.read_text(encoding="utf-8"))
    workspace, actor = UUID(fixture["workspace"]), UUID(fixture["actor"])
    engine = create_async_engine(
        target(), hide_parameters=True, connect_args={"connect_timeout": 3}
    )
    try:
        async with engine.begin() as connection:
            await guard(connection)
            if action == "expire":
                await connection.execute(
                    text(
                        "ALTER TABLE app.approval_requests DISABLE TRIGGER owner_decision_immutable"
                    )
                )
                result = await connection.execute(
                    text("""
                    UPDATE app.approval_requests
                    SET created_at=now()-interval '25 hours', expires_at=now()-interval '1 hour'
                    WHERE workspace_id=:workspace AND id=:approval
                """),
                    {"workspace": workspace, "approval": UUID(fixture["expiring"]["approval_id"])},
                )
                await connection.execute(
                    text(
                        "ALTER TABLE app.approval_requests ENABLE TRIGGER owner_decision_immutable"
                    )
                )
            else:
                before, after = (
                    ("ACTIVE", "REVOKED") if action == "revoke" else ("REVOKED", "ACTIVE")
                )
                result = await connection.execute(
                    text("""
                    UPDATE platform.workspace_memberships m SET status=:after
                    FROM platform.auth_credentials c
                    WHERE m.workspace_id=:workspace AND m.user_account_id=:actor
                      AND c.user_account_id=m.user_account_id AND c.login=:login
                      AND m.role='OWNER' AND m.status=:before
                """),
                    dict(
                        workspace=workspace,
                        actor=actor,
                        login=fixture["login"],
                        before=before,
                        after=after,
                    ),
                )
            assert result.rowcount == 1
    finally:
        await engine.dispose()


if __name__ == "__main__":
    _, fixture_path, operation = sys.argv
    assert operation in ("expire", "revoke", "restore")
    asyncio.run(change_fixture(Path(fixture_path), operation))
