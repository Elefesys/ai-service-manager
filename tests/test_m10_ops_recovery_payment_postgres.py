"""Ops Resync through PostgreSQL, authenticated HTTP and a controlled TEST shop."""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import datetime
from uuid import UUID, uuid4

import httpx
import pytest
from asm.client_payments.reconciliation import PaymentReconciliation
from m10_ops_recovery_fixtures import (
    locked_recovery_row,
    request_waiting_for_expiry,
    short_ops_session,
    wait_through_expiry,
)
from m10_ops_recovery_payment_fixtures import (
    payment_ops_session,
    prepared_payment_operator,
    prepared_payment_recovery,
)
from sqlalchemy import text
from test_m2_1_postgres import query
from test_m8_payment_reconciliation_postgres import approval_pg as approval_pg
from test_m8_payment_reconciliation_postgres import assessment_pg as assessment_pg
from test_m8_payment_reconciliation_postgres import auth as auth
from test_m8_payment_reconciliation_postgres import db as db
from test_m8_payment_reconciliation_postgres import inbox, movements
from test_m8_payment_reconciliation_postgres import intake_pg as intake_pg
from test_m8_payment_reconciliation_postgres import payment_webhook as payment_webhook
from test_m8_payment_reconciliation_postgres import portfolio_runtime_pg as portfolio_runtime_pg
from test_m8_payment_reconciliation_postgres import pricing_pg as pricing_pg
from test_m8_payment_reconciliation_postgres import scheduling_pg as scheduling_pg
from test_m8_payment_reconciliation_postgres import search_pg as search_pg
from test_m8_payment_reconciliation_postgres import seeded as seeded
from test_m8_payment_reconciliation_postgres import service_request_pg as service_request_pg
from test_m10_platform_ops_postgres import denied
from test_tenancy_postgres import B

pytestmark = pytest.mark.integration
REASON = "Проверить состояние подтверждённого объекта"
LOCK_PAYMENT = "SELECT id FROM platform.payment_reconciliation_inbox WHERE id=:target FOR UPDATE"


@pytest.fixture
async def resync_setup(scheduling_pg, auth, payment_webhook):
    h = scheduling_pg
    webhook, _ = payment_webhook
    async with (
        prepared_payment_recovery(h, auth, webhook) as seed,
        prepared_payment_operator(h.migrator, seed.workspace_id) as operator,
    ):
        yield h, seed, operator


async def payment_card(client, seed):
    response = await client.get(seed.diagnostics_path)
    assert response.status_code == 200
    assert seed.provider_id not in response.text
    assert seed.peer_provider_id not in response.text
    (selected,) = [
        item
        for item in response.json()["items"]
        if (item["kind"], item["id"]) == ("payment", str(seed.target_id))
    ]
    assert selected["action"] == "resync"
    return selected


async def selected_payment(client, seed):
    selected = await payment_card(client, seed)
    assert selected["state"] == "READY"
    assert selected["payment"]["checkout_provider_status"] == "pending"
    assert selected["payment"]["reconciliation_provider_status"] is None
    assert selected["payment"]["reconciliation_observed_at"] is None
    return {"version": selected["version"], "reason": REASON}


@asynccontextmanager
async def during_get(wire, request):
    wire.resume = asyncio.Event()
    pending = asyncio.create_task(request)
    try:
        await asyncio.wait_for(wire.started.wait(), 10)
        yield pending
    except BaseException:
        pending.cancel()
        await asyncio.gather(pending, return_exceptions=True)
        raise
    finally:
        wire.resume.set()


async def command_record(migrator, key):
    async with migrator.begin() as c:
        result = await c.execute(
            text("""
              SELECT id,actor_id,workspace_id,target_id,expected_state,command_key,
                correlation_id,status,reason_code,result_id,reason
              FROM platform.ops_recovery_receipts WHERE command_key=:key
            """),
            {"key": key},
        )
        return result.mappings().one()


async def audit_sequence(migrator, key):
    async with migrator.begin() as c:
        result = await c.execute(
            text("""
              SELECT actor_id,actor_kind,workspace_id,action,target_id,expected_state,
                reason,command_key,receipt_id,correlation_id,outcome,reason_code
              FROM platform.ops_recovery_audit WHERE command_key=:key ORDER BY occurred_at,id
            """),
            {"key": key},
        )
        return result.mappings().all()


async def test_resync_one_get_survives_simultaneous_replay_and_lost_response(resync_setup):
    h, seed, operator = resync_setup
    peer_before = await inbox(h, seed.peer_provider_id)
    posts_before = seed.wire.posts
    key = uuid4()

    async with payment_ops_session(operator, seed.observation()) as (ops, csrf):
        body = await selected_payment(ops, seed)
        headers = csrf | {"Idempotency-Key": str(key)}
        async with during_get(
            seed.wire,
            ops.post(
                seed.path(),
                headers=headers,
                json=body,
                extensions={"drop_resync_response": True},
            ),
        ) as lost:
            second = await ops.post(seed.path(), headers=headers, json=body)
            assert second.status_code == 200
            pending = second.json()
            assert pending["status"] == "IN_PROGRESS"
            assert pending["reason_code"] == "OBSERVING"
            assert "claim" not in pending
            assert seed.wire.verified_gets == []
        with pytest.raises(httpx.ReadError, match="Synthetic lost response"):
            await lost

    saved = await command_record(h.migrator, key)
    assert (saved["status"], saved["reason_code"]) == ("COMPLETED", "PAYMENT_CONFIRMED")
    assert saved["actor_id"] == operator.id and saved["target_id"] == seed.target_id
    assert saved["workspace_id"] == seed.workspace_id
    assert saved["result_id"] is not None
    assert saved["id"] == UUID(pending["id"])
    assert saved["correlation_id"] == UUID(pending["correlation_id"])

    async with payment_ops_session(operator, seed.observation()) as (restarted, fresh_csrf):
        headers = fresh_csrf | {"Idempotency-Key": str(key)}
        repeats = [await restarted.post(seed.path(), headers=headers, json=body) for _ in range(2)]
        assert [response.status_code for response in repeats] == [200, 200]
        assert repeats[0].json() == repeats[1].json()
        result = repeats[0].json()
        assert result["id"] == str(saved["id"])
        assert result["correlation_id"] == str(saved["correlation_id"])
        assert result["result_id"] == str(saved["result_id"])
        assert result["target_id"] == str(seed.target_id)
        card = await payment_card(restarted, seed)
        assert (card["state"], card["reason_code"]) == ("DONE", "RECONCILED")
        metadata = card["payment"]
        assert (
            metadata["checkout_provider_status"],
            metadata["reconciliation_provider_status"],
        ) == (
            "pending",
            "succeeded",
        )
        (recorded,) = await query(
            h,
            "SELECT verified_at,amount_minor FROM app.payment_movements WHERE id=:id",
            id=saved["result_id"],
        )
        assert (
            datetime.fromisoformat(metadata["reconciliation_observed_at"])
            == recorded["verified_at"]
        )
        assert recorded["amount_minor"] == 50_000

    assert seed.wire.verified_gets == [("payments", seed.provider_id)]
    assert seed.wire.posts == posts_before
    assert len(await movements(h)) == 1
    assert (await inbox(h, seed.provider_id))["status"] == "DONE"
    assert await inbox(h, seed.peer_provider_id) == peer_before
    events = await audit_sequence(h.migrator, key)
    assert [(event["outcome"], event["reason_code"]) for event in events] == [
        ("IN_PROGRESS", "OBSERVING"),
        ("COMPLETED", "PAYMENT_CONFIRMED"),
    ]
    assert all(
        (
            event["actor_id"],
            event["actor_kind"],
            event["workspace_id"],
            event["action"],
            event["target_id"],
            event["expected_state"],
            event["command_key"],
            event["receipt_id"],
            event["correlation_id"],
            event["reason"],
        )
        == (
            operator.id,
            "PLATFORM_OPERATOR",
            seed.workspace_id,
            "resync",
            seed.target_id,
            body["version"],
            key,
            saved["id"],
            saved["correlation_id"],
            REASON,
        )
        for event in events
    )
    print(
        "U7 RESYNC",
        f"target={seed.target_id}",
        f"receipt={saved['id']}",
        f"movement={saved['result_id']}",
        f"peer={peer_before['id']}",
        "READY->DONE GET=1 additional_POST=0 peer=READY",
        flush=True,
    )


async def test_resync_refuses_foreign_subject_and_shop_and_keeps_unknown(resync_setup):
    h, seed, operator = resync_setup
    original = await inbox(h, seed.provider_id)
    peer = await inbox(h, seed.peer_provider_id)
    wrong_store = replace(seed.store, shop_id="90099")
    posts_before = seed.wire.posts

    async with payment_ops_session(operator, seed.observation(wrong_store)) as (ops, csrf):
        body = await selected_payment(ops, seed)
        mismatch = await ops.post(
            seed.path(), headers=csrf | {"Idempotency-Key": str(uuid4())}, json=body
        )
        denied(mismatch, 403, "ACCESS_DENIED")
    async with payment_ops_session(operator, seed.observation()) as (ops, csrf):
        elsewhere = await ops.post(
            seed.path(B), headers=csrf | {"Idempotency-Key": str(uuid4())}, json=body
        )
        denied(elsewhere, 403, "ACCESS_DENIED")
        stale = await ops.post(
            seed.path(),
            headers=csrf | {"Idempotency-Key": str(uuid4())},
            json=body | {"version": "0" * 64},
        )
        assert stale.status_code == 200
        assert (stale.json()["status"], stale.json()["reason_code"]) == (
            "DENIED",
            "STALE_TARGET",
        )
        assert seed.wire.verified_gets == []
        assert await inbox(h, seed.provider_id) == original

        seed.wire.read_failure = 503
        key = uuid4()
        headers = csrf | {"Idempotency-Key": str(key)}
        response = await ops.post(seed.path(), headers=headers, json=body)
        assert response.status_code == 200
        result = response.json()
        assert (result["status"], result["reason_code"], result["result_id"]) == (
            "UNKNOWN",
            "GET_UNAVAILABLE",
            None,
        )
        repeated = await ops.post(seed.path(), headers=headers, json=body)
        assert repeated.status_code == 200 and repeated.json() == result
    assert await movements(h) == []
    assert seed.wire.verified_gets == [("payments", seed.provider_id)]
    assert seed.wire.posts == posts_before
    assert await inbox(h, seed.peer_provider_id) == peer
    target = await inbox(h, seed.provider_id)
    assert target["status"] == "READY" and target["reason"] == "GET_UNAVAILABLE"


async def test_resync_rechecks_operator_authority_after_provider_get(resync_setup):
    h, seed, operator = resync_setup
    key = uuid4()
    posts_before = seed.wire.posts
    async with payment_ops_session(operator, seed.observation()) as (ops, csrf):
        body = await selected_payment(ops, seed)
        headers = csrf | {"Idempotency-Key": str(key)}
        async with during_get(
            seed.wire, ops.post(seed.path(), headers=headers, json=body)
        ) as pending:
            async with h.migrator.begin() as c:
                await c.execute(
                    text("""
                      UPDATE platform.ops_recovery_permissions SET revoked_at=clock_timestamp()
                      WHERE (user_account_id,workspace_id,action)=(:actor,:workspace,'resync')
                    """),
                    {"actor": operator.id, "workspace": seed.workspace_id},
                )
        denied(await pending, 403, "ACCESS_DENIED")
        denied(await ops.post(seed.path(), headers=headers, json=body), 403, "ACCESS_DENIED")
    assert await movements(h) == []
    assert seed.wire.posts == posts_before
    assert seed.wire.verified_gets == [("payments", seed.provider_id)]
    record = await command_record(h.migrator, key)
    assert (record["status"], record["reason_code"], record["result_id"]) == (
        "DENIED",
        "ACCESS_DENIED",
        None,
    )


async def test_resync_expired_before_admission_keeps_observation_unclaimed(resync_setup):
    h, seed, operator = resync_setup
    prior = "SELECT to_jsonb(q) FROM platform.payment_reconciliation_inbox q WHERE id=:id"
    before = await query(h, prior, id=seed.target_id)
    peer = await inbox(h, seed.peer_provider_id)
    posts = seed.wire.posts
    key = uuid4()
    async with payment_ops_session(operator, seed.observation()) as (ops, csrf):
        body = await selected_payment(ops, seed)
        headers = csrf | {"Idempotency-Key": str(key)}
        response = await request_waiting_for_expiry(
            h.migrator,
            ops,
            LOCK_PAYMENT,
            seed.target_id,
            lambda: ops.post(seed.path(), headers=headers, json=body),
        )
        denied(response, 401, "SESSION_REQUIRED")
    assert await query(h, prior, id=seed.target_id) == before
    assert await inbox(h, seed.peer_provider_id) == peer
    assert seed.wire.verified_gets == [] and seed.wire.posts == posts
    assert await movements(h) == [] and await audit_sequence(h.migrator, key) == []
    print(
        f"R1 Resync admission 401 inbox={seed.target_id} READY GET=0 POST=0 movements=0", flush=True
    )


async def test_resync_expired_at_apply_leaves_normal_reconciliation_recoverable(resync_setup):
    h, seed, operator = resync_setup
    posts = seed.wire.posts
    peer = await inbox(h, seed.peer_provider_id)
    key = uuid4()
    async with payment_ops_session(operator, seed.observation()) as (ops, csrf):
        body = await selected_payment(ops, seed)
        headers = csrf | {"Idempotency-Key": str(key)}
        expires_at = await short_ops_session(h.migrator, ops)
        async with during_get(
            seed.wire, ops.post(seed.path(), headers=headers, json=body)
        ) as pending:
            async with locked_recovery_row(h.migrator, LOCK_PAYMENT, seed.target_id) as holder:
                assert seed.wire.resume is not None
                seed.wire.resume.set()
                await wait_through_expiry(h.migrator, holder, expires_at)
        denied(await asyncio.wait_for(pending, 5), 401, "SESSION_REQUIRED")
    assert seed.wire.verified_gets == [("payments", seed.provider_id)]
    assert seed.wire.posts == posts and await movements(h) == []
    assert await inbox(h, seed.peer_provider_id) == peer
    assert (await inbox(h, seed.provider_id))["status"] == "LEASED"
    record = await command_record(h.migrator, key)
    assert (record["status"], record["reason_code"], record["result_id"]) == (
        "IN_PROGRESS",
        "OBSERVING",
        None,
    )
    assert [(r["outcome"], r["reason_code"]) for r in await audit_sequence(h.migrator, key)] == [
        ("IN_PROGRESS", "OBSERVING"),
    ]
    print(
        f"R1 Resync apply 401 inbox={seed.target_id} receipt={record['id']} "
        "LEASED GET=1 POST=0 movements=0 audit=OBSERVING",
        flush=True,
    )

    # The ordinary worker still owns recovery once the abandoned lease expires.
    await query(
        h,
        """UPDATE platform.payment_reconciliation_inbox SET lease_until=clock_timestamp()-interval '1 second'
           WHERE id=:id RETURNING id""",
        id=seed.target_id,
    )
    normal = PaymentReconciliation(h.kernel, seed.provider, {seed.store.scope: seed.store})
    # A separate worker can own the other queued object while this lease is recovered.
    async with locked_recovery_row(h.migrator, LOCK_PAYMENT, peer["id"]):
        assert await normal.run_once()
    assert seed.wire.verified_gets == [("payments", seed.provider_id)] * 2
    assert seed.wire.posts == posts
    assert (await inbox(h, seed.provider_id))["status"] == "DONE"
    assert (await inbox(h, seed.peer_provider_id)) == peer
    (movement,) = await movements(h)
    assert movement["amount_minor"] == 50_000 and movement["credited"]
    assert await command_record(h.migrator, key) == record


@pytest.mark.parametrize(
    ("provider_status", "receipt_status", "receipt_reason", "state", "reason", "fact"),
    [
        ("canceled", "COMPLETED", "PAYMENT_CANCELED", "IGNORED", "PAYMENT_CANCELED", "canceled"),
        ("pending", "UNKNOWN", "UNCONFIRMED_PAYMENT", "READY", "UNCONFIRMED_PAYMENT", None),
    ],
)
async def test_diagnostics_describe_reconciliation_evidence_without_borrowing_checkout_status(
    resync_setup,
    provider_status,
    receipt_status,
    receipt_reason,
    state,
    reason,
    fact,
):
    h, seed, operator = resync_setup
    (provider_object,) = seed.wire.objects.values()
    provider_object.update(status=provider_status, paid=False)
    posts = seed.wire.posts
    async with payment_ops_session(operator, seed.observation()) as (ops, csrf):
        body = await selected_payment(ops, seed)
        response = await ops.post(
            seed.path(),
            headers=csrf | {"Idempotency-Key": str(uuid4())},
            json=body,
        )
        assert response.status_code == 200
        result = response.json()
        assert (result["status"], result["reason_code"], result["result_id"]) == (
            receipt_status,
            receipt_reason,
            None,
        )
        card = await payment_card(ops, seed)
        assert (card["state"], card["reason_code"]) == (state, reason)
        assert card["payment"]["checkout_provider_status"] == "pending"
        assert card["payment"]["reconciliation_provider_status"] == fact
        assert card["payment"]["reconciliation_observed_at"] is None
    assert seed.wire.verified_gets == [("payments", seed.provider_id)]
    assert seed.wire.posts == posts and await movements(h) == []
    print(
        f"R1 payment inbox={seed.target_id} receipt={result['id']} {state}/{reason} "
        f"checkout=pending observation={fact} observed_at=None GET=1 POST=0 movements=0",
        flush=True,
    )
