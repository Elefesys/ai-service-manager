"""Owner-only M9.2B reminders through M6, PostgreSQL and the durable worker."""

import asyncio
import json
import os
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from asm.messaging.adapter import ControlledAdapter
from asm.messaging.database import MessagingDatabase
from asm.messaging.errors import Code, MessagingError
from asm.messaging.models import OutcomeKind
from asm.messaging.results import parse_claim
from asm.messaging.worker import Worker
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from test_m2_1_postgres import query
from test_m2_1_schema_postgres import _migrate
from test_m3_1_native_context_postgres import claim_job, control, scalar
from test_m3_2_escalations_postgres import serial_clock
from test_m5_intake_postgres import application, next_turn, summary
from test_m6_owner_decisions_postgres import (
    AB,
    CONFIRM,
    assert_denial,
    contract,
    endpoint,
    owner_get,
    owner_open,
    owner_post,
    source_url,
)
from test_m6_owner_decisions_postgres import approval_pg as approval_pg
from test_m6_owner_decisions_postgres import assessment_pg as assessment_pg
from test_m6_owner_decisions_postgres import auth as auth
from test_m6_owner_decisions_postgres import db as db
from test_m6_owner_decisions_postgres import intake_pg as intake_pg
from test_m6_owner_decisions_postgres import portfolio_runtime_pg as portfolio_runtime_pg
from test_m6_owner_decisions_postgres import pricing_pg as pricing_pg
from test_m6_owner_decisions_postgres import search_pg as search_pg
from test_m6_owner_decisions_postgres import seeded as seeded
from test_m6_owner_decisions_postgres import service_request_pg as service_request_pg
from test_m6_pricing_postgres import draft_for_size, publish, sign_in
from test_m6_service_assessments_api_postgres import create_draft
from test_m6_service_requests_api_postgres import route
from test_m6_service_requests_postgres import revise_body, source_pin
from test_m8_refund_postgres import paid_checkout as paid_checkout
from test_m8_refund_postgres import payment_webhook as payment_webhook
from test_m8_refund_postgres import scheduling_pg as scheduling_pg
from test_tenancy_postgres import BA, BB, UA, A, B

pytestmark = pytest.mark.integration
WITHDRAW = AB | {"operation": "WITHDRAW"}
WAIT_KIND = "OWNER_DECISION_TIMER"


async def sql(h, query_text, **params):
    async with h.migrator.begin() as conn:
        return (await conn.execute(text(query_text), params)).rowcount


async def prepare_works(
    h, auth, *, linked=False, enable=True, unknown=False, token=None, defer_m3_timers=False
):
    await publish(h, contract())
    if token is None:
        token = await sign_in(auth)
    cid, worker, model, delivery, flower = await draft_for_size(h, auth, token, "20 mm")
    if unknown:
        h.adapter.outcome = OutcomeKind.UNKNOWN
    try:
        await worker.execute(await claim_job(h, delivery["send_job_id"]))
    finally:
        if unknown:
            h.adapter.outcome = OutcomeKind.SUCCESS
    model.values = {
        "idea": "bird",
        "placement": "shoulder",
        "approximate_size": "21 mm",
        "style": "linework",
    }
    model.switch = True
    _, delivery = await next_turn(h, worker, "Separate bird shoulder, 21 mm, linework")
    bird = await create_draft(auth, cid, token, await summary(h, cid))
    await worker.execute(await claim_job(h, delivery["send_job_id"]))
    revision = "1"
    if linked:
        model.values = {}
        model.category = "COVER_UP"
        model.switch = False
        await next_turn(h, worker, "The flower covers an old tattoo")
        projection = await summary(h, cid)
        edited = await auth.client.patch(
            f"{route(cid)}/{flower}",
            headers=token | {"Idempotency-Key": str(uuid4())},
            json={
                "expected_revision": "1",
                "expected_version": projection["version"],
                "expected_fingerprint": projection["fingerprint"],
                "selection": "ONE_WORK",
                "source": source_pin(projection["sources"][-1]),
            },
        )
        assert (edited.status_code, edited.json()) == (200, {"request_id": flower})
        revision = "2"
        if defer_m3_timers:
            # Keep backdated M3 timers out of the turn drain until the test claims them.
            assert (
                await sql(
                    h,
                    """UPDATE platform.messaging_jobs j
                       SET available_at=greatest(j.available_at,clock_timestamp()+interval '10 minutes')
                       FROM app.escalations e
                       WHERE (j.workspace_id,j.escalation_id)=(e.workspace_id,e.id)
                         AND e.workspace_id=:ws AND e.conversation_id=:cid
                         AND j.kind='ESCALATION_TIMER' AND j.status='READY'""",
                    ws=A,
                    cid=cid,
                )
                == 3
            )
    # Finish existing turn work before measuring the effects of the owner timer.
    dialogue = Worker(h.kernel, h.adapter)
    async with asyncio.timeout(12):
        while await dialogue.run_once():
            pass
    if enable:
        assert (
            await sql(
                h,
                """INSERT INTO platform.owner_decision_wait_policies
            (workspace_id,business_id,revision,enabled,delay_minutes) VALUES(:ws,:business,1,true,5)""",
                ws=A,
                business=BA,
            )
            == 1
        )
    return (
        cid,
        token,
        await owner_open(auth, endpoint(cid, flower), token, revision),
        await owner_open(auth, endpoint(cid, bird), token),
        worker,
        model,
    )


def approval_path(card):
    return endpoint(card["conversation_id"], card["request_id"]) + "/" + card["approval_id"]


async def wait(h, card):
    (row,) = await query(
        h,
        """SELECT w.*,j.status,j.available_at FROM platform.owner_decision_waits w
        LEFT JOIN platform.messaging_jobs j ON (j.workspace_id,j.id)=(w.workspace_id,w.job_id)
        WHERE (w.workspace_id,w.approval_id)=(:ws,:approval)""",
        ws=A,
        approval=card["approval_id"],
    )
    return dict(row)


async def ready(h, job):
    assert (
        await sql(
            h,
            """UPDATE platform.messaging_jobs SET available_at=clock_timestamp()
        WHERE id=:job AND status='READY'""",
            job=job,
        )
        == 1
    )


def time(value):
    return datetime.fromisoformat(value).astimezone(UTC)


@asynccontextmanager
async def at(h, moment, name="platform.owner_decision_wait_now()"):
    original = await scalar(h, "SELECT pg_get_functiondef(to_regprocedure(:name))", name=name)
    async with h.migrator.begin() as conn:
        assert (await conn.execute(text("SELECT current_user,current_database()"))).one() == (
            "asm_migrator",
            "asm_test",
        )
        assert original.count("clock_timestamp()") == 1
        await conn.execute(
            text(original.replace("clock_timestamp()", f"'{moment.isoformat()}'::timestamptz"))
        )
    try:
        yield
    finally:
        await sql(h, original)


class NoDelivery(ControlledAdapter):
    def __init__(self):
        super().__init__(environment="TEST")

    async def send(self, permit):
        self.calls += 1
        raise AssertionError("An owner timer must not send a client message")


async def effects(h):
    guarded = (
        "app.messages",
        "app.outbox_events",
        "app.appointments",
        "app.resource_allocations",
        "app.reservation_holds",
        "app.payment_movements",
        "platform.manual_payment_movements",
        "app.payment_checkout_attempts",
    )
    snapshot = {
        name: await scalar(
            h, f"SELECT coalesce(jsonb_agg(to_jsonb(r) ORDER BY r.id),'[]') FROM {name} r"
        )
        for name in guarded
    }
    # Before 0055 the dispatch timestamp is absent. Upgrading historical rows must leave it null.
    for event in snapshot["app.outbox_events"]:
        event.setdefault("dispatch_started_at", None)
    return snapshot


@asynccontextmanager
async def restarted(adapter, *, barrier=None):
    engine = create_async_engine(os.environ["ASM_DATABASE_URL"], hide_parameters=True)
    try:
        yield Worker(MessagingDatabase(engine, barrier=barrier, environment="TEST"), adapter)
    finally:
        await engine.dispose()


def report(case, **facts):
    print("M9.2B", json.dumps({"case": case, **facts}, default=str, ensure_ascii=False), flush=True)


async def read_card(auth, card):
    return await owner_get(auth, approval_path(card))


async def test_two_works_one_internal_mark_and_m6_replay(approval_pg, auth):
    h = approval_pg
    cid, token, flower, bird, *_ = await prepare_works(h, auth)
    a, b = await wait(h, flower), await wait(h, bird)
    assert a["due_at"] == time(flower["created_at"]) + timedelta(minutes=5) < b["due_at"]
    assert a["reminded_at"] is b["reminded_at"] is None
    assert flower["wait_reminders"] == bird["wait_reminders"] == []
    assert (await owner_open(auth, endpoint(cid, flower["request_id"]), token)) == flower
    original = await effects(h)
    adapter = NoDelivery()
    assert await h.kernel.claim_job("m9-early") is None
    await control(h, cid, "TAKEOVER")
    assert (
        await scalar(h, "SELECT control_mode FROM app.conversations WHERE id=:id", id=cid)
        == "HUMAN"
    )
    await ready(h, a["job_id"])
    async with at(h, a["due_at"]), restarted(adapter) as other:
        results = await asyncio.gather(Worker(h.kernel, adapter).run_once(), other.run_once())
    assert sorted(results) == [False, True]
    after = await read_card(auth, flower)
    (mark,) = after["wait_reminders"]
    assert (mark["source"], mark["ordinal"], time(mark["recorded_at"])) == (
        "APPROVAL",
        1,
        a["due_at"],
    )
    assert await read_card(auth, bird) == bird

    submitted, repeated = await asyncio.gather(
        owner_post(auth, approval_path(flower), token, CONFIRM),
        owner_post(auth, approval_path(flower), token, CONFIRM),
    )
    assert submitted == repeated
    assert submitted["decision"]["terms"]["amount_minor"] == 395_001
    assert submitted["decision"]["terms"]["occupied_minutes"] == 75
    assert submitted["wait_reminders"] == [mark] and submitted["status"] == "APPROVED"
    async with restarted(adapter) as fresh:
        assert await fresh.database.recover_expired() == 0
        assert not await fresh.run_once()
    assert await read_card(auth, flower) == submitted and await read_card(auth, bird) == bird
    assert (await wait(h, flower))["job_id"] == a["job_id"]
    assert (await wait(h, bird))["job_id"] == b["job_id"]
    assert await effects(h) == original and adapter.calls == 0
    assert (
        await auth.client.get(approval_path(bird).rsplit("/", 1)[0] + "/" + flower["approval_id"])
    ).status_code == 404
    assert (
        await auth.client.get(approval_path(flower).replace(str(BA), str(BB)))
    ).status_code == 404
    assert (await auth.client.get(f"/api/v1/workspaces/{B}/service-approvals")).status_code == 403
    other, *_ = await application(h, {"idea": "separate client"})
    foreign_client = approval_path(flower).replace(str(cid), str(other))
    assert (await auth.client.get(foreign_client)).status_code == 404
    assert (
        await auth.client.get(source_url(foreign_client, flower["basis"]["intent_source"]))
    ).status_code == 404
    report(
        "two-works",
        flower=flower["approval_id"],
        bird=bird["approval_id"],
        flower_request=flower["request_id"],
        bird_request=bird["request_id"],
        flower_revision=flower["request_revision"],
        bird_revision=bird["request_revision"],
        assignee=flower["assignee_user_account_id"],
        original_expiry=flower["expires_at"],
        bird_expiry=bird["expires_at"],
        job=a["job_id"],
        due=mark["due_at"],
        marks=[0, 1, len(submitted["wait_reminders"])],
        bird_marks=0,
        decision=submitted["decision"]["decision_id"],
        client_calls=adapter.calls,
        other_effects=0,
    )


async def test_reminder_preserves_confirmed_visit_hold_payment_and_unknown(paid_checkout):
    h = paid_checkout.h
    _, _, flower, bird, *_ = await prepare_works(
        h, paid_checkout.auth, unknown=True, token=paid_checkout.token
    )
    a = await wait(h, flower)
    original = await effects(h)
    (appointment,) = original["app.appointments"]
    (allocation,) = original["app.resource_allocations"]
    (hold,) = original["app.reservation_holds"]
    (payment,) = original["app.payment_movements"]
    (unknown,) = [row for row in original["app.outbox_events"] if row["status"] == "UNKNOWN"]
    assert appointment["allocation_id"] == allocation["id"] and appointment["hold_id"] == hold["id"]
    assert payment["amount_minor"] == 50_000
    assert unknown["attempt_id"] is not None
    shop_requests = list(paid_checkout.provider.requests)
    adapter = NoDelivery()
    await ready(h, a["job_id"])
    async with at(h, a["due_at"]), restarted(adapter) as worker:
        await worker.execute(await claim_job(h, a["job_id"]))
    async with restarted(adapter) as worker:
        assert await worker.database.recover_expired() == 0
        assert not await worker.run_once()
    assert len((await read_card(paid_checkout.auth, flower))["wait_reminders"]) == 1
    assert await read_card(paid_checkout.auth, bird) == bird
    assert await effects(h) == original and adapter.calls == 0
    assert paid_checkout.provider.requests == shop_requests
    report(
        "durable-business-facts",
        appointment=appointment["id"],
        appointment_state=appointment["status"],
        visit_start=appointment["visit_start"],
        allocation=allocation["id"],
        hold=hold["id"],
        hold_confirmed_by=appointment["id"],
        hold_expires_at=hold["expires_at"],
        payment=payment["id"],
        amount_minor=payment["amount_minor"],
        unknown_outbox=unknown["id"],
        marks=[0, 1, 1],
        shop_calls=0,
        client_calls=0,
    )


@pytest.mark.parametrize("operation", ["APPROVE", "WITHDRAW"])
async def test_owner_command_wins_after_timer_claim(approval_pg, auth, operation):
    h = approval_pg
    cid, token, flower, bird, *_ = await prepare_works(h, auth)
    await control(h, cid, "TAKEOVER")
    a = await wait(h, flower)
    original = await effects(h)
    reached, release = asyncio.Event(), asyncio.Event()
    adapter = NoDelivery()

    async def barrier(stage):
        if stage == "owner_decision_wait_before_record":
            reached.set()
            await release.wait()

    await ready(h, a["job_id"])
    async with at(h, a["due_at"]), restarted(adapter, barrier=barrier) as worker:
        async with asyncio.timeout(12):
            pending = asyncio.create_task(worker.run_once())
            try:
                await reached.wait()
                still_claimed = await wait(h, flower)
                assert still_claimed["status"] == "RUNNING" and still_claimed["reminded_at"] is None
                decided = await owner_post(
                    auth,
                    approval_path(flower),
                    token,
                    CONFIRM if operation == "APPROVE" else WITHDRAW,
                )
            finally:
                release.set()
            assert await pending
    assert decided["status"] == ("APPROVED" if operation == "APPROVE" else "REVOKED")
    assert await read_card(auth, flower) == decided and decided["wait_reminders"] == []
    assert await read_card(auth, bird) == bird
    assert (await wait(h, flower))["status"] == "SUCCEEDED"
    async with restarted(adapter) as fresh:
        assert not await fresh.run_once()
    assert await effects(h) == original and adapter.calls == 0
    report(
        "after-claim-" + operation,
        approval=flower["approval_id"],
        job=a["job_id"],
        marks=0,
        client_calls=0,
    )


@pytest.mark.parametrize("case", ["expiry", "late", "rights", "policy", "revision"])
async def test_old_wait_ends_without_an_internal_mark(approval_pg, auth, case):
    h = approval_pg
    cid, token, flower, bird, intake, model = await prepare_works(h, auth)
    a = await wait(h, flower)
    moment = a["due_at"]
    if case in {"expiry", "late"}:
        moment = time(flower["expires_at"]) + timedelta(minutes=case == "late")
    elif case == "rights":
        await sql(
            h,
            """UPDATE platform.workspace_memberships SET role='ADMIN',version=version+1
          WHERE (workspace_id,user_account_id)=(:ws,:actor)""",
            ws=A,
            actor=UA,
        )
    elif case == "policy":
        await sql(
            h,
            """UPDATE platform.owner_decision_wait_policies SET enabled=false
          WHERE (workspace_id,business_id)=(:ws,:business)""",
            ws=A,
            business=BA,
        )
    elif case == "revision":
        model.values = {"approximate_size": "28 mm"}
        model.correction = True
        model.switch = False
        await next_turn(h, intake, "Corrected flower size 28 mm")
        projection = await summary(h, cid)
        request = flower["request_id"]
        draft = (await auth.client.get(route(cid), params={"request_id": request})).json()
        changed = await auth.client.patch(
            f"{route(cid)}/{request}",
            headers=token | {"Idempotency-Key": str(uuid4())},
            json=revise_body(projection, draft, "approximate_size"),
        )
        assert (changed.status_code, changed.json()) == (200, {"request_id": request})
        await assert_denial(auth, approval_path(flower), token, CONFIRM, 409, "STALE_STATE")
        assert await read_card(auth, bird) == bird
        await control(h, cid, "TAKEOVER")
    original = await effects(h)
    await ready(h, a["job_id"])
    adapter = NoDelivery()
    async with at(h, moment), restarted(adapter) as worker:
        await worker.execute(await claim_job(h, a["job_id"]))
    if case in {"expiry", "late"}:
        async with at(h, moment, "platform.approval_owner_decide(uuid,uuid,uuid,uuid,jsonb)"):
            await assert_denial(
                auth, approval_path(flower), token, CONFIRM, 409, "APPROVAL_EXPIRED"
            )
    assert (await wait(h, flower))["reminded_at"] is None
    assert (await wait(h, bird))["reminded_at"] is None
    assert await effects(h) == original and adapter.calls == 0
    report(
        case,
        approval=flower["approval_id"],
        deadline=flower["expires_at"],
        observed=moment,
        marks=0,
        client_calls=0,
    )


async def m3_job(h, escalation, step):
    return await scalar(
        h,
        "SELECT id FROM platform.messaging_jobs WHERE escalation_id=:id AND step=:step",
        id=escalation,
        step=step,
    )


async def execute_m3_step(h, worker, job):
    await ready(h, job)
    available = await scalar(
        h, "SELECT available_at FROM platform.messaging_jobs WHERE id=:id", id=job
    )
    async with h.runtime.engine.begin() as conn:
        result = (
            await conn.execute(
                text("SELECT platform.messaging_claim('m9-m3',clock_timestamp(),:at,:cursor)"),
                {"at": available, "cursor": UUID(int=job.int - 1)},
            )
        ).scalar_one()
    assert result["id"] == str(job)
    claim = None
    if result["step"] == "CLAIMED":
        claim = parse_claim(result["claim"])
        await worker.execute(claim)
    else:
        assert result["step"] == "TERMINALIZED"
    assert (
        await scalar(h, "SELECT status FROM platform.messaging_jobs WHERE id=:id", id=job)
        == "SUCCEEDED"
    )
    return claim


async def test_revoked_approval_does_not_restore_linked_m3_action(approval_pg, auth):
    h = approval_pg
    _, token, flower, bird, *_ = await prepare_works(h, auth, linked=True)
    escalation = flower["related_escalation_id"]
    other, *_ = await application(h, {}, category="COVER_UP", message_text="Cover an old tattoo")
    independent = await scalar(
        h, "SELECT id FROM app.escalations WHERE conversation_id=:id", id=other
    )
    base = f"/api/v1/workspaces/{A}/escalations"
    separate = await owner_get(auth, f"{base}/{independent}")
    assert separate["can_resolve"] and separate["can_cancel"]

    decided = await owner_post(auth, approval_path(flower), token, CONFIRM)
    revoked = await owner_post(
        auth, approval_path(flower), token, WITHDRAW | {"expected_version": decided["version"]}
    )
    assert revoked["status"] == "REVOKED"
    before = await effects(h)
    adapter = NoDelivery()
    async with serial_clock(h) as (_, set_clock), restarted(adapter) as worker:
        job = await m3_job(h, escalation, "REMIND_2")
        due = await scalar(
            h, "SELECT second_reminder_at FROM app.escalations WHERE id=:id", id=escalation
        )
        await set_clock(due.astimezone(UTC))
        await execute_m3_step(h, worker, job)
        current = await owner_get(auth, f"{base}/{escalation}")
        pending = await owner_get(auth, base)
        limited = await owner_get(auth, f"{base}?limit=1")
        archive = await owner_get(auth, f"{base}?status=ALL")
        second = await owner_get(auth, f"{base}/{independent}")
        flags = ("status", "validity", "waiting", "can_resolve", "can_cancel")
        assert await read_card(auth, flower) == revoked
        assert await read_card(auth, bird) == bird
        assert await effects(h) == before and not adapter.calls
        report(
            "R1-01-queue",
            approval=flower["approval_id"],
            escalation=escalation,
            linked={key: current[key] for key in flags},
            open_ids=[item["escalation_id"] for item in pending["items"]],
            independent=second["escalation_id"],
            independent_actions=[second["can_resolve"], second["can_cancel"]],
            bird=bird["approval_id"],
            bird_expiry=bird["expires_at"],
            bird_can_resolve=bird["can_resolve"],
            client_calls=adapter.calls,
        )
        assert [current[key] for key in flags] == ["PENDING", "APPROVAL_LINKED", None, False, False]
        assert pending["items"] == limited["items"] == [second] and limited["next_cursor"] is None
        assert (
            next(item for item in archive["items"] if item["escalation_id"] == escalation)
            == current
        )
        assert {key: second[key] for key in (*flags, "reminders")} == {
            key: separate[key] for key in (*flags, "reminders")
        }
        request = {
            "expected_conversation_id": current["conversation_id"],
            "expected_client_id": current["client_id"],
            "expected_escalation_version": current["version"],
            "expected_control_generation": current["current_context"]["control_generation"],
            "expected_context_version": current["current_context"]["context_version"],
        }
        for operation, body in (
            ("resolve", request | {"answer_text": "Внутренний ответ"}),
            ("cancel", request),
        ):
            await assert_denial(
                auth,
                f"{base}/{escalation}/{operation}",
                token | {"Idempotency-Key": str(uuid4())},
                body,
                409,
                "STALE_STATE",
            )
        assert await effects(h) == before


@pytest.mark.parametrize("first_mark", [False, True])
async def test_reopened_approval_owns_only_its_m3_marks(approval_pg, auth, first_mark):
    h = approval_pg
    cid, token, flower, bird, *_ = await prepare_works(h, auth, linked=True)
    escalation = flower["related_escalation_id"]
    adapter = NoDelivery()
    if first_mark:
        async with serial_clock(h) as (_, set_clock), restarted(adapter) as worker:
            due = await scalar(h, "SELECT due_at FROM app.escalations WHERE id=:id", id=escalation)
            await set_clock(due.astimezone(UTC))
            await execute_m3_step(h, worker, await m3_job(h, escalation, "REMIND_1"))
    revoked = await owner_post(auth, approval_path(flower), token, WITHDRAW)
    assert revoked["status"] == "REVOKED"
    assert len(revoked["wait_reminders"]) == int(first_mark)
    before = await effects(h)
    path = endpoint(cid, flower["request_id"])
    new = await owner_open(auth, path, token, flower["request_revision"])
    assert new["approval_id"] != revoked["approval_id"]
    assert new["related_escalation_id"] == escalation and new["can_resolve"]
    job = await m3_job(h, escalation, "REMIND_2")
    due = await scalar(
        h, "SELECT second_reminder_at FROM app.escalations WHERE id=:id", id=escalation
    )
    async with serial_clock(h) as (_, set_clock), restarted(adapter) as worker:
        await set_clock(due.astimezone(UTC))
        claim = await execute_m3_step(h, worker, job)
    assert claim is not None
    after = [await read_card(auth, card) for card in (revoked, new)]
    async with restarted(adapter) as fresh:
        with pytest.raises(MessagingError) as replay:
            await fresh.execute(claim)
        assert replay.value.code == Code.STALE_CLAIM
        assert not await fresh.run_once()
    assert await owner_open(auth, path, token, flower["request_revision"]) == after[1]
    persisted = [await read_card(auth, card) for card in (revoked, new)]
    assert persisted == after and await read_card(auth, bird) == bird
    assert await effects(h) == before and not adapter.calls
    report(
        "R1-02-history",
        escalation=escalation,
        old=revoked["approval_id"],
        new=new["approval_id"],
        old_before=revoked["wait_reminders"],
        new_before=new["wait_reminders"],
        old_after=after[0]["wait_reminders"],
        new_after=after[1]["wait_reminders"],
        after_replay_restart=[len(card["wait_reminders"]) for card in persisted],
        retired_at=await scalar(
            h,
            "SELECT retired_at FROM app.approval_requests WHERE id=:id",
            id=revoked["approval_id"],
        ),
        bird=bird["approval_id"],
        bird_expiry=bird["expires_at"],
        timer_messages=0,
        timer_outbox=0,
        client_calls=adapter.calls,
    )
    assert new["wait_reminders"] == []
    assert after[0] == revoked
    (mark,) = after[1]["wait_reminders"]
    assert (mark["source"], mark["ordinal"], time(mark["recorded_at"])) == ("ESCALATION", 2, due)


@pytest.mark.parametrize("takeover_before_mark", [False, True])
async def test_shared_m3_wait_uses_one_card_and_preserves_m6_in_human(
    approval_pg, auth, takeover_before_mark
):
    h = approval_pg
    cid, token, flower, bird, *_ = await prepare_works(h, auth, linked=True)
    a, b = await wait(h, flower), await wait(h, bird)
    escalation = a["escalation_id"]
    assert flower["related_escalation_id"] == str(escalation)
    assert a["job_id"] is None and b["escalation_id"] is None and b["job_id"] is not None
    before = await effects(h)
    adapter = NoDelivery()
    job = await m3_job(h, escalation, "REMIND_1")
    if takeover_before_mark:
        async with at(h, a["due_at"]):
            await control(h, cid, "TAKEOVER")
        own = await wait(h, flower)
        assert own["job_id"] is not None
        await ready(h, own["job_id"])
        async with at(h, own["due_at"]), restarted(adapter) as worker:
            await worker.execute(await claim_job(h, own["job_id"]))
        source = "APPROVAL"
    else:
        due = await scalar(h, "SELECT due_at FROM app.escalations WHERE id=:id", id=escalation)
        async with serial_clock(h) as (_, set_clock):
            await set_clock(due.astimezone(UTC))
            await ready(h, job)
            await Worker(h.kernel, adapter).execute(await claim_job(h, job))
        source = "ESCALATION"
    current = await read_card(auth, flower)
    assert current["status"] == "PENDING" and current["can_resolve"]
    assert [mark["source"] for mark in current["wait_reminders"]] == [source]
    assert await effects(h) == before
    decision = await owner_post(auth, approval_path(flower), token, CONFIRM)
    assert decision["status"] == "APPROVED"
    after_decision = await effects(h)
    async with serial_clock(h) as (_, set_clock), restarted(adapter) as worker:
        for step, field in (("REMIND_2", "second_reminder_at"), ("EXPIRE", "expires_at")):
            due = await scalar(
                h, f"SELECT {field} FROM app.escalations WHERE id=:id", id=escalation
            )
            await set_clock(due.astimezone(UTC))
            timer = await m3_job(h, escalation, step)
            await execute_m3_step(h, worker, timer)
    assert (
        await scalar(
            h, "SELECT second_reminded_at FROM app.escalations WHERE id=:id", id=escalation
        )
        is None
    )
    assert (await read_card(auth, flower))["wait_reminders"] == current["wait_reminders"]
    assert await read_card(auth, bird) == bird
    assert await effects(h) == after_decision and adapter.calls == 0
    report(
        "linked-human" if takeover_before_mark else "linked-m3",
        approval=flower["approval_id"],
        bird=bird["approval_id"],
        escalation=escalation,
        marks=[0, 1, 1],
        source=source,
        client_calls=0,
    )


async def test_upgrade_preserves_existing_approvals_without_enrolling_old_waits(approval_pg, auth):
    h = approval_pg
    adapter = NoDelivery()
    await _migrate("downgrade", "0047")
    try:
        cid, token, flower, bird, *_ = await prepare_works(h, auth, linked=True, enable=False)
        escalation = UUID(flower["related_escalation_id"])
        due = await scalar(h, "SELECT due_at FROM app.escalations WHERE id=:id", id=escalation)
        job = await m3_job(h, escalation, "REMIND_1")
        async with serial_clock(h) as (_, set_clock), restarted(adapter) as worker:
            await set_clock(due.astimezone(UTC))
            await ready(h, job)
            await worker.execute(await claim_job(h, job))
        m3 = await scalar(
            h, "SELECT to_jsonb(e) FROM app.escalations e WHERE id=:id", id=escalation
        )
        assert m3["first_reminded_at"] is not None
        await owner_post(auth, approval_path(bird), token, CONFIRM)
        revoked = await owner_post(
            auth, approval_path(bird), token, WITHDRAW | {"expected_version": "2"}
        )
        before = await effects(h)
    finally:
        await _migrate("upgrade", "0058")
    a = await read_card(auth, flower)
    b = await read_card(auth, bird)
    (mark,) = a["wait_reminders"]
    assert a == flower | {"wait_reminders": [mark]} and b == revoked
    assert mark["source"] == "ESCALATION" and time(mark["recorded_at"]) == time(
        m3["first_reminded_at"]
    )
    assert (
        await scalar(h, "SELECT to_jsonb(e) FROM app.escalations e WHERE id=:id", id=escalation)
        == m3
    )
    assert (await wait(h, flower))["escalation_id"] == escalation
    assert await effects(h) == before
    standalone = await owner_open(auth, endpoint(cid, bird["request_id"]), token)
    assert standalone["approval_id"] != b["approval_id"] and standalone["can_resolve"]
    assert standalone["wait_reminders"] == []
    assert (await owner_post(auth, approval_path(standalone), token, CONFIRM))[
        "status"
    ] == "APPROVED"
    assert (
        await scalar(
            h, "SELECT count(*) FROM platform.messaging_jobs WHERE kind=:kind", kind=WAIT_KIND
        )
        == 0
    )
    report(
        "0047-to-0048",
        flower=a["approval_id"],
        bird=b["approval_id"],
        escalation=a["related_escalation_id"],
        m3_marks=[1, 1],
        new_marks=0,
        client_calls=adapter.calls,
    )


async def prepare_works_with_first_m3_mark(h, auth, adapter):
    async with serial_clock(h) as (_, set_clock):
        now = await scalar(h, "SELECT clock_timestamp()")
        await set_clock(now.astimezone(UTC) - timedelta(minutes=3))
        cid, token, flower, bird, *_ = await prepare_works(
            h, auth, linked=True, enable=False, defer_m3_timers=True
        )
    async with serial_clock(h) as (_, set_clock), restarted(adapter) as worker:
        now = await scalar(h, "SELECT clock_timestamp()")
        await set_clock(now.astimezone(UTC))
        await execute_m3_step(
            h, worker, await m3_job(h, flower["related_escalation_id"], "REMIND_1")
        )
    return cid, token, flower, bird


async def prepare_revoked_upgrade(h, auth, adapter, *, first_mark=False):
    """Create and withdraw a linked approval using the installed 0047 commands."""
    await _migrate("downgrade", "0047")
    try:
        if first_mark:
            cid, token, flower, bird = await prepare_works_with_first_m3_mark(h, auth, adapter)
            command = WITHDRAW
        else:
            cid, token, flower, bird, *_ = await prepare_works(h, auth, linked=True, enable=False)
            approved = await owner_post(auth, approval_path(flower), token, CONFIRM)
            assert approved["status"] == "APPROVED"
            command = WITHDRAW | {"expected_version": approved["version"]}
        escalation = flower["related_escalation_id"]
        revoked = await owner_post(auth, approval_path(flower), token, command)
        legacy = await scalar(
            h, "SELECT to_jsonb(e) FROM app.escalations e WHERE id=:id", id=escalation
        )
        retired = await scalar(
            h, "SELECT retired_at FROM app.approval_requests WHERE id=:id", id=flower["approval_id"]
        )
        assert revoked["status"] == "REVOKED" and not revoked["wait_reminders"]
        assert legacy["status"] == "PENDING" and legacy["second_reminded_at"] is None
        if first_mark:
            assert time(flower["created_at"]) <= time(legacy["first_reminded_at"]) < retired
        else:
            assert legacy["first_reminded_at"] is None
        before = await effects(h)
    finally:
        await _migrate("upgrade", "0058")
    assert (
        await scalar(h, "SELECT to_jsonb(e) FROM app.escalations e WHERE id=:id", id=escalation)
        == legacy
    )
    assert await read_card(auth, bird) == bird and await effects(h) == before
    assert not adapter.calls
    return cid, token, revoked, bird, legacy, retired


async def replay_m3_after_restart(adapter, claim):
    assert claim is not None
    async with restarted(adapter) as fresh:
        assert await fresh.database.recover_expired() == 0
        with pytest.raises(MessagingError) as replay:
            await fresh.execute(claim)
        assert replay.value.code == Code.STALE_CLAIM


async def read_legacy_escalation(h, escalation):
    return await scalar(h, "SELECT to_jsonb(e) FROM app.escalations e WHERE id=:id", id=escalation)


async def prepare_answered_upgrade(h, auth, adapter, decision_body=CONFIRM):
    await _migrate("downgrade", "0047")
    try:
        _, token, flower, bird = await prepare_works_with_first_m3_mark(h, auth, adapter)
        legacy = await read_legacy_escalation(h, flower["related_escalation_id"])
        assert legacy["status"] == "PENDING" and legacy["second_reminded_at"] is None
        decided = await owner_post(auth, approval_path(flower), token, decision_body)
        assert (
            time(flower["created_at"])
            <= time(legacy["first_reminded_at"])
            < time(decided["decision"]["decided_at"])
            < time(legacy["second_reminder_at"])
        )
        assert decided["decision"]["submitted"]["operation"] == decision_body["operation"]
        assert decided["wait_reminders"] == []
        other, *_ = await application(
            h, {}, category="COVER_UP", message_text="Cover an old tattoo"
        )
        independent = await scalar(
            h, "SELECT id FROM app.escalations WHERE conversation_id=:id", id=other
        )
        separate = await owner_get(auth, f"/api/v1/workspaces/{A}/escalations/{independent}")
        assert separate["can_resolve"] and separate["can_cancel"]
        before = await effects(h)
    finally:
        await _migrate("upgrade", "0058")
    assert await read_legacy_escalation(h, legacy["id"]) == legacy
    assert await effects(h) == before and not adapter.calls
    return token, decided, bird, legacy, separate


async def run_second_m3_mark_after_upgrade(h, auth, adapter, card, legacy):
    escalation = legacy["id"]
    async with serial_clock(h) as (_, set_clock), restarted(adapter) as worker:
        await set_clock(time(legacy["second_reminder_at"]))
        claim = await execute_m3_step(h, worker, await m3_job(h, escalation, "REMIND_2"))
    after_timer = (await read_card(auth, card), await read_legacy_escalation(h, escalation))
    await replay_m3_after_restart(adapter, claim)
    after_restart = (await read_card(auth, card), await read_legacy_escalation(h, escalation))
    return after_timer, after_restart


@pytest.mark.parametrize(
    ("decision_body", "status"),
    [
        pytest.param(CONFIRM, "APPROVED", id="APPROVE"),
        pytest.param(
            AB | {"operation": "CLARIFY", "note": "Уточнить цвет"}, "CLARIFICATION", id="CLARIFY"
        ),
        pytest.param(AB | {"operation": "DECLINE"}, "DECLINED", id="DECLINE"),
    ],
)
async def test_upgrade_archives_m3_after_owner_answer(approval_pg, auth, decision_body, status):
    h = approval_pg
    adapter = NoDelivery()
    token, decided, bird, legacy, separate = await prepare_answered_upgrade(
        h, auth, adapter, decision_body
    )
    escalation = legacy["id"]
    independent = separate["escalation_id"]
    base = f"/api/v1/workspaces/{A}/escalations"
    before = await effects(h)
    upgraded = await read_card(auth, decided)
    after_timer, after_restart = await run_second_m3_mark_after_upgrade(
        h, auth, adapter, decided, legacy
    )
    assert await effects(h) == before and not adapter.calls

    current = await owner_get(auth, f"{base}/{escalation}")
    pending = await owner_get(auth, base)
    archive = await owner_get(auth, base + "?status=ALL")
    independent_now = await owner_get(auth, f"{base}/{independent}")
    assert await read_card(auth, bird) == bird
    request = {
        "expected_conversation_id": current["conversation_id"],
        "expected_client_id": current["client_id"],
        "expected_escalation_version": current["version"],
        "expected_control_generation": current["current_context"]["control_generation"],
        "expected_context_version": current["current_context"]["context_version"],
        "answer_text": "Внутренний ответ по старому обращению",
    }
    response = await auth.client.post(
        f"{base}/{escalation}/resolve",
        headers=token | {"Idempotency-Key": str(uuid4())},
        json=request,
    )
    result = response.json()
    resolve = [response.status_code, result.get("outcome") or result.get("error", {}).get("code")]
    m3_counts = [
        sum(row[key] is not None for key in ("first_reminded_at", "second_reminded_at"))
        for row in (legacy, after_timer[1], after_restart[1])
    ]
    open_ids = [item["escalation_id"] for item in pending["items"]]
    report(
        "R3-upgrade-answered",
        operation=decision_body["operation"],
        approval=decided["approval_id"],
        request_id=decided["request_id"],
        m6_expires=decided["expires_at"],
        decision=decided["decision"]["decision_id"],
        decided_at=decided["decision"]["decided_at"],
        terms=decided["decision"]["terms"],
        escalation=escalation,
        first_m3_mark=legacy["first_reminded_at"],
        second_m3_mark=after_restart[1]["second_reminded_at"],
        m3_marks=m3_counts,
        m6_marks=[card["wait_reminders"] for card in (upgraded, after_timer[0], after_restart[0])],
        linked_validity=current["validity"],
        linked_actions=[current["can_resolve"], current["can_cancel"]],
        open_ids=open_ids,
        independent=independent,
        independent_actions=[independent_now["can_resolve"], independent_now["can_cancel"]],
        resolve=resolve,
        bird=bird["approval_id"],
        bird_expiry=bird["expires_at"],
        bird_can_resolve=bird["can_resolve"],
        timer_messages=0,
        timer_outbox=0,
        client_calls=adapter.calls,
    )
    assert resolve == [409, "STALE_STATE"] and await effects(h) == before
    assert m3_counts == [1, 1, 1] and after_timer[1] == after_restart[1] == legacy
    assert current["validity"] == "APPROVAL_LINKED" and current["waiting"] is None
    assert not current["can_resolve"] and not current["can_cancel"]
    assert open_ids == [independent]
    fields = ("status", "validity", "can_resolve", "can_cancel", "reminders")
    assert [pending["items"][0][key] for key in fields] == [separate[key] for key in fields]
    assert [independent_now[key] for key in fields] == [separate[key] for key in fields]
    archived = next(item for item in archive["items"] if item["escalation_id"] == escalation)
    assert [archived[key] for key in fields] == [current[key] for key in fields]
    assert upgraded["status"] == status
    (mark,) = upgraded["wait_reminders"]
    assert (mark["source"], mark["ordinal"], time(mark["recorded_at"])) == (
        "ESCALATION",
        1,
        time(legacy["first_reminded_at"]),
    )
    assert after_timer[0] == after_restart[0] == upgraded == decided | {"wait_reminders": [mark]}
    assert (await wait(h, decided))["job_id"] is None


async def test_upgrade_preserves_both_marks_after_m3_expires_first(approval_pg, auth):
    h = approval_pg
    adapter = NoDelivery()
    await _migrate("downgrade", "0047")
    try:
        _, token, flower, bird, *_ = await prepare_works(h, auth, linked=True, enable=False)
        escalation = flower["related_escalation_id"]
        scheduled = await read_legacy_escalation(h, escalation)
        before = await effects(h)
        async with serial_clock(h) as (_, set_clock), restarted(adapter) as worker:
            await set_clock(time(scheduled["due_at"]))
            await execute_m3_step(h, worker, await m3_job(h, escalation, "REMIND_1"))
            await set_clock(time(scheduled["second_reminder_at"]))
            claim = await execute_m3_step(h, worker, await m3_job(h, escalation, "REMIND_2"))
            await set_clock(time(scheduled["expires_at"]))
            await execute_m3_step(h, worker, await m3_job(h, escalation, "EXPIRE"))
        legacy = await read_legacy_escalation(h, escalation)
        assert legacy["status"] == "EXPIRED"
        assert (
            time(flower["created_at"])
            <= time(legacy["first_reminded_at"])
            < time(legacy["second_reminded_at"])
            < time(legacy["expires_at"])
        )
        pending = await read_card(auth, flower)
        assert pending["can_resolve"] and pending["expires_at"] == flower["expires_at"]
        assert pending["decision"] is None and not pending["wait_reminders"]
    finally:
        await _migrate("upgrade", "0058")
    upgraded = await read_card(auth, flower)
    await replay_m3_after_restart(adapter, claim)
    restored = await read_card(auth, flower)
    assert await read_legacy_escalation(h, escalation) == legacy and await effects(h) == before
    assert not adapter.calls
    m3 = await owner_get(auth, f"/api/v1/workspaces/{A}/escalations/{escalation}")
    assert m3["status"] == "EXPIRED" and not m3["can_resolve"] and not m3["can_cancel"]
    answer_at = time(legacy["expires_at"]) + timedelta(minutes=1)
    assert answer_at < time(flower["expires_at"])
    async with at(h, answer_at, "platform.approval_owner_decide(uuid,uuid,uuid,uuid,jsonb)"):
        final = await owner_post(auth, approval_path(flower), token, CONFIRM)
    assert await read_card(auth, bird) == bird and not adapter.calls
    effects_after_answer = await effects(h)
    (quote,) = [
        row
        for row in effects_after_answer["app.outbox_events"]
        if row not in before["app.outbox_events"]
    ]
    (message,) = [
        row for row in effects_after_answer["app.messages"] if row not in before["app.messages"]
    ]
    assert (quote["kind"], quote["status"], quote["message_id"]) == (
        "SEND_QUOTE_TEXT",
        "PENDING",
        message["id"],
    )
    assert message["conversation_id"] == flower["conversation_id"]
    effects_after_answer["app.messages"].remove(message)
    effects_after_answer["app.outbox_events"].remove(quote)
    assert effects_after_answer == before
    report(
        "R3-upgrade-m3-expired",
        approval=flower["approval_id"],
        request_id=flower["request_id"],
        m6_expires=flower["expires_at"],
        escalation=escalation,
        m3_expires=legacy["expires_at"],
        m3_status=m3["status"],
        m3_marks=[legacy["first_reminded_at"], legacy["second_reminded_at"]],
        m6_marks=[card["wait_reminders"] for card in (upgraded, restored, final)],
        decision=final["decision"]["decision_id"],
        decided_at=final["decision"]["decided_at"],
        terms=final["decision"]["terms"],
        bird=bird["approval_id"],
        bird_expiry=bird["expires_at"],
        bird_can_resolve=bird["can_resolve"],
        timer_messages=0,
        timer_outbox=0,
        decision_quote_outbox=quote["id"],
        client_calls=adapter.calls,
    )
    marks = upgraded["wait_reminders"]
    assert [(mark["source"], mark["ordinal"], time(mark["recorded_at"])) for mark in marks] == [
        ("ESCALATION", 1, time(legacy["first_reminded_at"])),
        ("ESCALATION", 2, time(legacy["second_reminded_at"])),
    ]
    assert upgraded == restored == pending | {"wait_reminders": marks}
    assert (
        final["approval_id"] == flower["approval_id"]
        and final["expires_at"] == flower["expires_at"]
    )
    assert final["status"] == "APPROVED" and final["wait_reminders"] == marks
    assert time(final["decision"]["decided_at"]) == answer_at
    assert (await wait(h, flower))["job_id"] is None


async def test_upgrade_archives_revoked_flower_before_its_first_mark(approval_pg, auth):
    h = approval_pg
    adapter = NoDelivery()
    _, token, revoked, bird, legacy, retired = await prepare_revoked_upgrade(h, auth, adapter)
    escalation = legacy["id"]
    # A different basis still belongs to the normal M3 queue.
    other, *_ = await application(h, {}, category="COVER_UP", message_text="Cover an old tattoo")
    independent = await scalar(
        h, "SELECT id FROM app.escalations WHERE conversation_id=:id", id=other
    )
    base = f"/api/v1/workspaces/{A}/escalations"
    separate = await owner_get(auth, f"{base}/{independent}")
    worker = Worker(h.kernel, h.adapter)
    async with asyncio.timeout(12):
        while await worker.run_once():
            pass
    before = await effects(h)
    scheduled = await m3_job(h, escalation, "REMIND_1")
    async with serial_clock(h) as (_, set_clock):
        await set_clock(time(legacy["due_at"]))
        async with restarted(adapter) as worker:
            claim = await execute_m3_step(h, worker, scheduled)
        await replay_m3_after_restart(adapter, claim)
        card = await owner_get(auth, f"{base}/{escalation}")
        queue = await owner_get(auth, base)
        archive = await owner_get(auth, f"{base}?status=ALL")
        separate_after = await owner_get(auth, f"{base}/{independent}")
        marks = [
            reminder["recorded_at"] for reminder in card["reminders"] if reminder["recorded_at"]
        ]
        flags = ("status", "validity", "waiting", "can_resolve", "can_cancel")
        assert await read_card(auth, bird) == bird and await effects(h) == before
        assert not adapter.calls
        report(
            "R2-upgrade-revoked-before-mark",
            approval=revoked["approval_id"],
            escalation=escalation,
            retired_at=retired,
            m3={key: card[key] for key in flags},
            open_ids=[item["escalation_id"] for item in queue["items"]],
            m3_marks_before=0,
            m3_marks_after_restart=marks,
            independent=separate["escalation_id"],
            independent_actions=[separate_after["can_resolve"], separate_after["can_cancel"]],
            bird=bird["approval_id"],
            bird_expiry=bird["expires_at"],
            timer_messages=0,
            timer_outbox=0,
            client_calls=adapter.calls,
        )
        assert [card[key] for key in flags] == ["PENDING", "APPROVAL_LINKED", None, False, False]
        assert marks == [] and await read_card(auth, revoked) == revoked
        assert queue["items"] == [separate_after]
        assert separate_after["can_resolve"] and separate_after["can_cancel"]
        assert separate_after["reminders"] == separate["reminders"]
        assert (
            next(item for item in archive["items"] if item["escalation_id"] == escalation) == card
        )
        command = {
            "expected_conversation_id": card["conversation_id"],
            "expected_client_id": card["client_id"],
            "expected_escalation_version": card["version"],
            "expected_control_generation": card["current_context"]["control_generation"],
            "expected_context_version": card["current_context"]["context_version"],
        }
        for operation, body in (
            ("resolve", command | {"answer_text": "Внутренний ответ"}),
            ("cancel", command),
        ):
            await assert_denial(
                auth,
                f"{base}/{escalation}/{operation}",
                token | {"Idempotency-Key": str(uuid4())},
                body,
                409,
                "STALE_STATE",
            )
        assert await effects(h) == before


async def test_upgrade_keeps_legacy_mark_with_revoked_flower_when_reopened(approval_pg, auth):
    h = approval_pg
    adapter = NoDelivery()
    cid, token, revoked, bird, legacy, retired = await prepare_revoked_upgrade(
        h, auth, adapter, first_mark=True
    )
    escalation = legacy["id"]
    path = endpoint(cid, revoked["request_id"])
    old = await read_card(auth, revoked)
    current = await owner_open(auth, path, token, revoked["request_revision"])
    assert current["approval_id"] != old["approval_id"] and current["can_resolve"]
    assert current["related_escalation_id"] == escalation
    before = await effects(h)
    second = time(legacy["second_reminder_at"])
    async with serial_clock(h) as (_, set_clock), restarted(adapter) as worker:
        await set_clock(second)
        claim = await execute_m3_step(h, worker, await m3_job(h, escalation, "REMIND_2"))
    recorded = [await read_card(auth, card) for card in (old, current)]
    await replay_m3_after_restart(adapter, claim)
    assert await owner_open(auth, path, token, revoked["request_revision"]) == recorded[1]
    restored = [await read_card(auth, card) for card in (old, current)]
    assert restored == recorded and await read_card(auth, bird) == bird
    assert await effects(h) == before and not adapter.calls
    report(
        "R2-upgrade-revoked-with-mark",
        escalation=escalation,
        old=old["approval_id"],
        new=current["approval_id"],
        retired_at=retired,
        reopened_at=current["created_at"],
        legacy_first=legacy["first_reminded_at"],
        after_open=[card["wait_reminders"] for card in (old, current)],
        after_timer=[card["wait_reminders"] for card in recorded],
        after_replay_restart=[len(card["wait_reminders"]) for card in restored],
        bird=bird["approval_id"],
        bird_expiry=bird["expires_at"],
        timer_messages=0,
        timer_outbox=0,
        client_calls=adapter.calls,
    )
    assert old["status"] == "REVOKED" and current["status"] == "PENDING"
    assert not current["wait_reminders"] and recorded[0] == old
    (first,) = old["wait_reminders"]
    (second_mark,) = recorded[1]["wait_reminders"]
    assert (first["source"], first["ordinal"], time(first["recorded_at"])) == (
        "ESCALATION",
        1,
        time(legacy["first_reminded_at"]),
    )
    assert (second_mark["source"], second_mark["ordinal"], time(second_mark["recorded_at"])) == (
        "ESCALATION",
        2,
        second,
    )


async def test_m6_remains_open_across_earlier_m3_expiry(approval_pg, auth):
    h = approval_pg
    cid, token, flower, bird, *_ = await prepare_works(h, auth, linked=True)
    goal = await wait(h, flower)
    escalation = goal["escalation_id"]
    before = await effects(h)
    adapter = NoDelivery()
    async with serial_clock(h) as (_, set_clock), restarted(adapter) as worker:
        for step, column in (("REMIND_1", "due_at"), ("EXPIRE", "expires_at")):
            instant = await scalar(
                h, f"SELECT {column} FROM app.escalations WHERE id=:i", i=escalation
            )
            await set_clock(instant.astimezone(UTC))
            await execute_m3_step(h, worker, await m3_job(h, escalation, step))
    assert (
        await scalar(h, "SELECT status FROM app.escalations WHERE id=:i", i=escalation) == "EXPIRED"
    )
    assert instant.astimezone(UTC) < time(flower["expires_at"])
    await control(h, cid, "TAKEOVER")
    card = await read_card(auth, flower)
    assert card["can_resolve"] and card["decision"] is None
    assert card["expires_at"] == flower["expires_at"]
    assert len(card["wait_reminders"]) == 1 and (await wait(h, flower))["job_id"] is None
    assert await read_card(auth, bird) == bird
    assert await effects(h) == before and not adapter.calls
    instant_after = instant + timedelta(minutes=1)
    async with at(h, instant_after, "platform.approval_owner_decide(uuid,uuid,uuid,uuid,jsonb)"):
        final = await owner_post(auth, approval_path(flower), token, CONFIRM)
    assert final["status"] == "APPROVED" and final["wait_reminders"] == card["wait_reminders"]
    report(
        "m3-expired-m6-open",
        escalation=escalation,
        m3_expires=instant,
        approval=card["approval_id"],
        m6_expires=card["expires_at"],
        human_decision=final["decision"]["decision_id"],
        marks=1,
        client_calls=0,
    )


async def test_restart_recovers_claim_after_rollback(approval_pg, auth):
    h = approval_pg
    cid, _, flower, bird, *_ = await prepare_works(h, auth)
    await control(h, cid, "TAKEOVER")
    goal = await wait(h, flower)
    await ready(h, goal["job_id"])
    before = await effects(h)
    adapter = NoDelivery()

    async def crash(stage):
        if stage == "owner_decision_wait_before_commit":
            raise RuntimeError("TEST stop within the SQL transaction")

    async with at(h, goal["due_at"]), restarted(adapter, barrier=crash) as worker:
        with pytest.raises(RuntimeError, match="TEST stop"):
            await worker.execute(await claim_job(h, goal["job_id"]))
    rolled_back = await wait(h, flower)
    assert rolled_back["status"] == "RUNNING" and rolled_back["reminded_at"] is None
    assert (
        await sql(
            h,
            "UPDATE platform.messaging_jobs SET lease_until=clock_timestamp()-interval '1 second' WHERE id=:id AND status='RUNNING'",
            id=goal["job_id"],
        )
        == 1
    )
    async with at(h, goal["due_at"]), restarted(adapter) as worker:
        assert await worker.database.recover_expired() == 1
        await ready(h, goal["job_id"])
        await worker.execute(await claim_job(h, goal["job_id"]))
    async with restarted(adapter) as worker:
        assert await worker.database.recover_expired() == 0
        assert not await worker.run_once()
    final = await read_card(auth, flower)
    assert len(final["wait_reminders"]) == 1 and await read_card(auth, bird) == bird
    assert await effects(h) == before and not adapter.calls
    report(
        "rollback-restart",
        approval=flower["approval_id"],
        job=goal["job_id"],
        marks=[0, 0, 1, 1],
        client_calls=0,
    )
