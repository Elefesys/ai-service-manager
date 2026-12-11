"""Upgrade an existing checkout and recover its missed notification on PostgreSQL."""

import asyncio
import json
from dataclasses import replace
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
from asm.client_payments.reconciliation import PaymentReconciliation
from asm.client_payments.yookassa import YooKassa
from asm.messaging.database import MessagingDatabase
from asm.messaging.worker import Worker
from generic_pg_schema import assert_current_schema, assert_schema
from m7_scheduling_fixtures import ZONE, retire_fixture_work_dispatches
from m8_payment_checkout_fixtures import (
    SHOP,
    PaymentWire,
    ProviderWire,
    accept_work,
    checkout_worker,
    open_checkout,
    read_checkout,
    run_checkout,
)
from m8_payment_obligation_fixtures import get_path, hold_work
from sqlalchemy import text
from test_m2_1_postgres import query
from test_m2_1_schema_postgres import _migrate
from test_m3_1_native_context_postgres import scalar
from test_m8_payment_checkout_postgres import (
    approval_pg as approval_pg,
)
from test_m8_payment_checkout_postgres import (
    assessment_pg as assessment_pg,
)
from test_m8_payment_checkout_postgres import (
    attempts,
    modify,
    no_appointment,
)
from test_m8_payment_checkout_postgres import (
    auth as auth,
)
from test_m8_payment_checkout_postgres import (
    db as db,
)
from test_m8_payment_checkout_postgres import (
    intake_pg as intake_pg,
)
from test_m8_payment_checkout_postgres import (
    portfolio_runtime_pg as portfolio_runtime_pg,
)
from test_m8_payment_checkout_postgres import (
    pricing_pg as pricing_pg,
)
from test_m8_payment_checkout_postgres import (
    scheduling_pg as scheduling_pg,
)
from test_m8_payment_checkout_postgres import (
    search_pg as search_pg,
)
from test_m8_payment_checkout_postgres import (
    seeded as seeded,
)
from test_m8_payment_checkout_postgres import (
    service_request_pg as service_request_pg,
)

pytestmark = pytest.mark.integration


async def test_0039_checkout_survives_upgrade_and_fresh_worker_finds_missed_notification(
    scheduling_pg, auth
):
    h = scheduling_pg
    mutation, work = await accept_work(h, auth)
    day = datetime.now(ZoneInfo(ZONE)).date() + timedelta(days=1)
    provider = ProviderWire()
    await retire_fixture_work_dispatches(h, work)
    await _migrate("downgrade", "0039")
    try:
        async with h.migrator.connect() as conn:
            await assert_schema(conn, "0039", "payment_checkout_schema_profile")
        hold = await hold_work(h, work, day, "m82-before-upgrade")
        old_worker, old_provider = await checkout_worker(h, provider)
        try:
            opened = await open_checkout(auth, mutation, work, hold.hold_id, "m82-known-checkout")
            assert opened.status_code == 200
            (prepared,) = await attempts(h)
            await run_checkout(h, old_worker, prepared)
            (before,) = await attempts(h)
            (checkout,) = await query(
                h,
                """SELECT a.provider_id,a.provider_status,o.amount_minor,o.terms_sha256
                     FROM app.payment_checkout_attempts a JOIN app.payment_obligations o
                       ON (o.workspace_id,o.business_id,o.id)=(a.workspace_id,a.business_id,a.obligation_id)
                     WHERE a.id=:id""",
                id=before["id"],
            )
            assert before["delivery"] == "SENT" and before["status"] == "READY"
            assert before["expires_at"] == hold.expires_at and checkout["amount_minor"] == 50_000
            assert checkout["provider_status"] == "pending"
        finally:
            await old_provider.aclose()
    finally:
        await _migrate("upgrade", "0056")

    await h.runtime.check()
    async with h.migrator.connect() as conn:
        await assert_current_schema(conn)
    assert await attempts(h) == [before]
    stored = (await read_checkout(auth, work, hold.hold_id)).json()["checkout"]
    assert stored["id"] == str(before["id"])
    assert stored["obligation_id"] == str(before["obligation_id"])
    assert datetime.fromisoformat(stored["expires_at"]) == hold.expires_at
    owner_url = get_path(work, hold.hold_id)
    initial = await auth.client.get(owner_url)
    assert initial.status_code == 200
    obligation = initial.json()["obligation"]
    assert obligation["terms_sha256"] == checkout["terms_sha256"]
    assert (obligation["status"], obligation["received_minor"]) == ("UNPAID", 0)
    assert obligation["id"] == str(before["obligation_id"])

    (poll,) = await query(
        h,
        "SELECT id,kind,object_id,attempt_id,status,notified_at FROM platform.payment_reconciliation_inbox",
    )
    assert (
        poll["kind"],
        poll["object_id"],
        poll["attempt_id"],
        poll["status"],
        poll["notified_at"],
    ) == ("PAYMENT", checkout["provider_id"], before["id"], "READY", None)
    # Complete dialogue work already queued by the agreement/hold scenario.
    previous_dialogue = Worker(h.kernel, PaymentWire())
    async with asyncio.timeout(5):
        while await previous_dialogue.run_once():
            pass
    count_messages = await scalar(h, "SELECT count(*) FROM app.outbox_events")
    assert await scalar(h, "SELECT count(*) FROM app.payment_movements") == 0
    await no_appointment(h)

    # Advance only the poll schedule. The original hold and the provider object
    # remain intact while two transactions race for the known-ID lookup.
    await modify(
        h,
        "UPDATE platform.payment_reconciliation_inbox SET available_at=clock_timestamp() WHERE id=:id",
        id=poll["id"],
    )
    another_database = MessagingDatabase(h.runtime.engine)
    first, second = await asyncio.gather(
        h.kernel.claim_payment_reconciliation({SHOP.scope: SHOP.shop_id}),
        another_database.claim_payment_reconciliation({SHOP.scope: SHOP.shop_id}),
    )
    assert (first is None) != (second is None)
    lost = first or second
    assert lost is not None and lost.id == poll["id"] and lost.object_id == checkout["provider_id"]

    # The worker disappeared after committing its lease, before calling the
    # provider. Move the lease past its deadline to avoid waiting thirty seconds.
    await modify(
        h,
        "UPDATE platform.payment_reconciliation_inbox SET lease_until=clock_timestamp()-interval '1 second' WHERE id=:id",
        id=poll["id"],
    )
    async with h.runtime.engine.begin() as conn:
        rejected = (
            await conn.execute(
                text("SELECT platform.payment_reconciliation_finish(:id,:lease,NULL::jsonb)"),
                {"id": lost.id, "lease": lost.lease_token},
            )
        ).scalar_one()
    assert rejected == "STALE"
    assert await scalar(h, "SELECT count(*) FROM app.payment_movements") == 0
    assert provider.counters(old_worker.adapter) == {
        "post": 1,
        "payment_get": 0,
        "shop_get": 1,
        "objects": 1,
        "send_calls": 1,
        "delivered": 1,
    }

    (object_state,) = provider.objects.values()
    object_state.update(status="succeeded", paid=True)
    rotated = replace(SHOP, secret="test_rotated_synthetic_key")

    async def verify(request):
        assert request.method == "GET"
        assert request.url.path == f"/v3/payments/{checkout['provider_id']}"
        authenticated = next(
            httpx.BasicAuth(rotated.shop_id, rotated.secret).auth_flow(
                httpx.Request("GET", request.url)
            )
        )
        if request.headers["Authorization"] != authenticated.headers["Authorization"]:
            raise AssertionError("lookup did not use the rotated test key")
        return await provider.call(request)

    fresh_provider = YooKassa(environment="TEST", transport=httpx.MockTransport(verify))
    await h.runtime.engine.dispose()
    fresh_database = MessagingDatabase(h.runtime.engine)
    wire = PaymentWire()
    fresh = Worker(
        fresh_database,
        wire,
        reconciliation=PaymentReconciliation(
            fresh_database, fresh_provider, {rotated.scope: rotated}
        ),
    )
    try:
        assert fresh.checkout is None and fresh.worker_id != old_worker.worker_id
        assert await fresh.run_once()
        (done,) = await query(
            h,
            "SELECT id,status,attempts,notified_at,reason FROM platform.payment_reconciliation_inbox",
        )
        assert dict(done) == {
            "id": poll["id"],
            "status": "DONE",
            "attempts": 2,
            "notified_at": None,
            "reason": None,
        }
        checked = await auth.client.get(owner_url)
        assert checked.status_code == 200
        after = checked.json()
        assert after["hold_id"] == hold.hold_id
        assert datetime.fromisoformat(after["expires_at"]) == hold.expires_at
        assert after["obligation"] == obligation | {
            "status": "PAID",
            "received_minor": 50_000,
            "credited_minor": 50_000,
        }
        (movement,) = await query(
            h,
            "SELECT id,kind,provider_id,amount_minor,currency,attempt_id FROM app.payment_movements",
        )
        assert (
            movement["kind"],
            movement["provider_id"],
            movement["amount_minor"],
            movement["currency"],
            movement["attempt_id"],
        ) == ("PAYMENT", checkout["provider_id"], 50_000, "RUB", before["id"])
        assert await attempts(h) == [before]
        assert (await read_checkout(auth, work, hold.hold_id)).json()["checkout"] == stored

        # A later delivery of the same provider ID acknowledges the receipt but
        # cannot create another GET or movement, even with the rotated key.
        assert await fresh_database.receive_payment_notification(
            SHOP.shop_id, "payment.succeeded", checkout["provider_id"]
        )
        assert await fresh_database.claim_payment_reconciliation({SHOP.scope: SHOP.shop_id}) is None
        assert await scalar(h, "SELECT count(*) FROM app.payment_movements") == 1
        assert await scalar(h, "SELECT count(*) FROM app.outbox_events") == count_messages
        await no_appointment(h)
        assert provider.counters(wire) == {
            "post": 1,
            "payment_get": 1,
            "shop_get": 1,
            "objects": 1,
            "send_calls": 0,
            "delivered": 0,
        }
        print(
            "M8.2A P5",
            json.dumps(
                {
                    "case": "upgrade-known-checkout-missed-notification",
                    "obligation_id": before["obligation_id"],
                    "attempt_id": before["id"],
                    "expires_at": hold.expires_at,
                    "payment_id": checkout["provider_id"],
                    "movement_id": movement["id"],
                    "received_minor": 50_000,
                    "movements": 1,
                    "leases_before_restart": 1,
                    "appointments": 0,
                    "new_visit_confirmations": 0,
                    **provider.counters(wire),
                },
                default=str,
            ),
            flush=True,
        )
    finally:
        await fresh_provider.aclose()
