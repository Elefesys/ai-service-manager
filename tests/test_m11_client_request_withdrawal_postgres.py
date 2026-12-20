"""M11.1B withdrawal and new price revision through Telegram and the OWNER API."""

import asyncio
import json
import os
import socket
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import m11_a1
import pytest
import uvicorn
from asm.ai.contracts import AdapterResponse, validate_conversation_result
from asm.messaging.database import MessagingDatabase
from asm.messaging.errors import Code, MessagingError
from asm.service_requests.approvals import OpenApproval
from asm.service_requests.repository import ServiceRequestRepository
from asm.telegram.database import TelegramIngress
from generic_pg_schema import assert_current_schema, assert_schema
from m5_knowledge_search_fixtures import owner_unit
from m11_1b import configured_terms, pending_decision
from m11_1b_fixtures import drain_owner_wait, journey, photo_request
from m11_a1 import approval_pg as approval_pg
from m11_a1 import assessment_pg as assessment_pg
from m11_a1 import auth as auth
from m11_a1 import db as db
from m11_a1 import intake_pg as intake_pg
from m11_a1 import portfolio_runtime_pg as portfolio_runtime_pg
from m11_a1 import pricing_pg as pricing_pg
from m11_a1 import scheduling_pg as scheduling_pg
from m11_a1 import search_pg as search_pg
from m11_a1 import seeded as seeded
from m11_a1 import service_request_pg as service_request_pg
from m11_a1_fixtures import reply
from sqlalchemy.exc import SQLAlchemyError
from starlette.staticfiles import StaticFiles
from test_auth_postgres import LOGIN, browser
from test_m2_1_schema_postgres import _migrate
from test_m2_3_db_postgres import BOT, OWNER, observed
from test_m3_1_native_context_postgres import claim_job, scalar
from test_m4_delivery_postgres import run_turn
from test_m5_intake_postgres import next_turn, summary
from test_m6_owner_decisions_postgres import (
    CONFIRM,
    assert_denial,
    contract,
    endpoint,
    owner_get,
    owner_open,
    owner_post,
)
from test_m6_pricing_postgres import FIXED, MANUAL, draft_for_size, price, publish, sign_in
from test_m6_quote_acceptance_postgres import new_reply, process, telegram_inbox, tg_reply
from test_m6_service_assessments_api_postgres import create_draft, request_assessment
from test_m6_service_requests_api_postgres import route as request_route
from test_m6_service_requests_postgres import revise_body
from test_m9_owner_decision_wait_postgres import at, ready, restarted, sql, wait
from test_m11_accepted_quote_turn_postgres import consumer, turn_id
from test_tenancy_postgres import BA, BB, A, B

pytestmark = pytest.mark.integration
WITHDRAW = "Я отзываю свою заявку!"
REPRICE = "Прошу пересчитать цену по этой заявке. Новый размер 2,8 см."


async def pending(h, auth, *, timer=False):
    await publish(h, contract())
    token = await sign_in(auth)
    cid, worker, model, _, request = await draft_for_size(h, auth, token, "20 mm", telegram=True)
    if timer:
        await sql(
            h,
            """INSERT INTO platform.owner_decision_wait_policies
          (workspace_id,business_id,revision,enabled,delay_minutes) VALUES(:w,:b,1,true,5)""",
            w=A,
            b=BA,
        )
    url = endpoint(cid, request)
    card = await owner_open(auth, url, token)
    assert card["can_resolve"] and card["status"] == "PENDING" and card["decision"] is None
    return url, card, token, worker, model


async def withdrawal_fact(h, approval):
    return await scalar(
        h,
        """SELECT (SELECT jsonb_build_object('inbox',a.client_withdrawal_inbox_id,
            'message',a.client_withdrawal_message_id,'version',a.client_withdrawal_source_version,
            'recorded_at',a.client_withdrawn_at,'retired_by',a.retired_by,
            'request',a.request_id,'revision',a.request_revision)
          FROM app.approval_requests a WHERE (a.workspace_id,a.id)=(:w,:id)
            AND a.client_withdrawn_at IS NOT NULL)""",
        w=A,
        id=approval,
    )


async def request_withdrawals(h, request_id):
    return await scalar(
        h,
        """SELECT coalesce(jsonb_agg(jsonb_build_object('inbox',id,'message',message_id,
          'revision',client_withdrawal_request_revision,'version',client_withdrawal_source_version,
          'size_mm',client_withdrawal_size_mm) ORDER BY completed_at,id),'[]')
          FROM platform.inbox_events WHERE (workspace_id,client_withdrawal_request_id)=(:w,:r)""",
        w=A,
        r=UUID(str(request_id)),
    )


async def no_commercial_effect(h):
    assert (
        await scalar(
            h,
            """SELECT
      (SELECT count(*) FROM app.owner_decisions WHERE workspace_id=:w)
      +(SELECT count(*) FROM app.quotes WHERE workspace_id=:w)
      +(SELECT count(*) FROM app.outbox_events WHERE workspace_id=:w AND kind='SEND_QUOTE_TEXT')
      +(SELECT count(*) FROM app.service_orders WHERE workspace_id=:w)
      +(SELECT count(*) FROM app.service_sessions WHERE workspace_id=:w)
      +(SELECT count(*) FROM app.appointments WHERE workspace_id=:w)
      +(SELECT count(*) FROM app.reservation_holds WHERE workspace_id=:w)
      +(SELECT count(*) FROM app.payment_checkout_attempts WHERE workspace_id=:w)
      +(SELECT count(*) FROM app.payment_movements WHERE workspace_id=:w)
      +(SELECT count(*) FROM platform.fiscal_receipt_obligations WHERE workspace_id=:w)
      +(SELECT count(*) FROM platform.messaging_jobs WHERE workspace_id=:w AND status='DEAD')""",
            w=A,
        )
        == 0
    )


async def new_revision_input(h, message, **telegram_fields):
    # Telegram dates are integral seconds. Use a provably later client source.
    await asyncio.sleep(1.05)
    reply = await new_reply(h, message, **telegram_fields)
    assert reply.code == "PROCESSED"
    return reply.message_id, await consumer(h, await turn_id(h, reply.message_id))


async def withdraw_before_revision(h, auth, url, card, token):
    _, claim = await new_revision_input(h, WITHDRAW)
    assert await h.kernel.enqueue_ai(claim) is None
    old = url + "/" + card["approval_id"]
    assert (await owner_get(auth, old))["status"] == "STALE"
    await assert_denial(auth, old, token, CONFIRM, 409, "STALE_STATE")
    fact = await withdrawal_fact(h, card["approval_id"])
    assert fact["revision"] == int(card["request_revision"]) and fact["retired_by"] is None
    return fact


async def save_revision_source(h, auth, card, token, message_id, field="approximate_size"):
    cid, request = UUID(card["conversation_id"]), card["request_id"]
    projection = await summary(h, cid)
    read = await auth.client.get(request_route(cid), params={"request_id": request})
    assert read.status_code == 200
    body = revise_body(projection, read.json(), field)
    assert str(body["source"]["message_id"]) == str(message_id)
    result = await auth.client.patch(
        f"{request_route(cid)}/{request}",
        headers=token | {"Idempotency-Key": str(uuid4())},
        json=body,
    )
    assert (result.status_code, result.json()) == (200, {"request_id": request})
    after = await auth.client.get(request_route(cid), params={"request_id": request})
    assert after.status_code == 200
    return after.json()["revision"]


@pytest.mark.parametrize("withdrawn", [False, True], ids=["control", "after-withdrawal"])
async def test_reprice_allows_one_approval_for_the_saved_revision(scheduling_pg, auth, withdrawn):
    h = scheduling_pg
    url, card, token, worker, model = await pending(h, auth)
    old = url + "/" + card["approval_id"]
    fact = await withdraw_before_revision(h, auth, url, card, token) if withdrawn else None

    message, claim = await new_revision_input(h, REPRICE)
    model.values = {"approximate_size": "2,8 см"}
    model.correction = True
    await run_turn(h, worker, claim)
    assert await save_revision_source(h, auth, card, token, message) == "2"

    fresh, repeat = await asyncio.gather(
        owner_open(auth, url, token, "2"), owner_open(auth, url, token, "2")
    )
    assert fresh == repeat
    assert (fresh["request_id"], fresh["status"], fresh["can_resolve"], fresh["decision"]) == (
        card["request_id"],
        "PENDING",
        True,
        None,
    )
    assert fresh["approval_id"] != card["approval_id"]
    stale = await owner_get(auth, old)
    assert (stale["status"], stale["can_resolve"], stale["decision"]) == ("STALE", False, None)
    async with browser(auth.settings) as (_, client):
        fresh_owner = SimpleNamespace(client=client, password=auth.password)
        fresh_token = await sign_in(fresh_owner)
        await assert_denial(fresh_owner, old, fresh_token, CONFIRM, 409, "STALE_STATE")
    assert await withdrawal_fact(h, card["approval_id"]) == fact
    await no_commercial_effect(h)

    if withdrawn:
        # A later owner edit retains the size fact but cannot reuse its permission.
        later, next_claim = await new_revision_input(h, "Место татуировки — запястье.")
        model.values = {"placement": "запястье"}
        await run_turn(h, worker, next_claim)
        assert await save_revision_source(h, auth, card, token, later, "placement") == "3"
        await assert_denial(auth, url, token, {"expected_revision": "3"}, 409, "STALE_STATE")
        await no_commercial_effect(h)


@pytest.mark.parametrize("source", ["earlier", "neutral", "model-size", "quote", "two-works"])
async def test_revision_without_current_client_reprice_is_blocked(scheduling_pg, auth, source):
    h = scheduling_pg
    url, card, token, worker, model = await pending(h, auth)
    if source != "earlier":
        await withdraw_before_revision(h, auth, url, card, token)
    if source == "two-works":
        model.values = {
            "idea": "bird",
            "placement": "shoulder",
            "approximate_size": "21 mm",
            "style": "linework",
        }
        model.switch = True
        await next_turn(h, worker, "Separate bird shoulder, 21 mm, linework")
        cid = UUID(card["conversation_id"])
        assert await create_draft(auth, cid, token, await summary(h, cid)) != card["request_id"]
        model.switch = False

    message_text = "Предпочитаю размер 28 mm." if source == "neutral" else REPRICE
    telegram_fields = (
        {"entities": [{"type": "blockquote", "offset": 0, "length": len(message_text)}]}
        if source == "quote"
        else {}
    )
    message, claim = await new_revision_input(h, message_text, **telegram_fields)
    # The model can quote a numeric substring, but it does not attest the measurement.
    value = {"model-size": "8 см", "neutral": "28 mm"}.get(source, "2,8 см")
    model.values = {"approximate_size": value}
    model.correction = True
    await run_turn(h, worker, claim)
    if source == "earlier":
        await withdraw_before_revision(h, auth, url, card, token)
    assert await save_revision_source(h, auth, card, token, message) == "2"
    await assert_denial(auth, url, token, {"expected_revision": "2"}, 409, "STALE_STATE")
    await assert_denial(auth, url + "/" + card["approval_id"], token, CONFIRM, 409, "STALE_STATE")
    await no_commercial_effect(h)


async def wait_for_blocked_transaction(h):
    async with asyncio.timeout(5):
        while not await scalar(
            h,
            """SELECT EXISTS(SELECT 1 FROM pg_locks
            WHERE NOT granted AND locktype IN ('advisory','transactionid','tuple'))""",
        ):
            await asyncio.sleep(0.01)


@pytest.mark.parametrize("when", ["none", "before-save", "before-open", "after-open"])
async def test_second_withdrawal_controls_the_new_approval(scheduling_pg, auth, when):
    h = scheduling_pg
    url, original, token, worker, model = await pending(h, auth)
    request = original["request_id"]
    original_fact = await withdraw_before_revision(h, auth, url, original, token)
    source, claim = await new_revision_input(h, REPRICE)
    model.values = {"approximate_size": "2,8 см"}
    model.correction = True
    await run_turn(h, worker, claim)

    async def cancel_again():
        message, claim = await new_revision_input(h, "Отзываю заявку.")
        assert await h.kernel.enqueue_ai(claim) is None
        return str(message)

    second = await cancel_again() if when == "before-save" else None
    assert await save_revision_source(h, auth, original, token, source) == "2"
    if when == "before-open":
        second = await cancel_again()
    if when in {"before-save", "before-open"}:
        for _ in range(2):
            await assert_denial(auth, url, token, {"expected_revision": "2"}, 409, "STALE_STATE")
        assert (
            await scalar(h, "SELECT count(*) FROM app.approval_requests WHERE workspace_id=:w", w=A)
            == 1
        )
    else:
        opened = await owner_open(auth, url, token, "2")
        assert opened["status"] == "PENDING" and opened["can_resolve"]
        target = url + "/" + opened["approval_id"]
        if when == "after-open":
            second = await cancel_again()
            closed = await owner_get(auth, target)
            assert (closed["status"], closed["can_resolve"], closed["decision"]) == (
                "STALE",
                False,
                None,
            )
            await assert_denial(auth, target, token, CONFIRM, 409, "STALE_STATE")
        else:
            # A delayed message predating the saved client source cannot close r2.
            earlier = await scalar(
                h,
                "SELECT extract(epoch FROM occurred_at)::bigint FROM app.messages WHERE id=:m",
                m=source,
            )
            assert (await new_reply(h, WITHDRAW, old_date=earlier - 1)).code == "PROCESSED"
            assert (await owner_post(auth, target, token, CONFIRM))["status"] == "APPROVED"
            assert await scalar(
                h,
                """SELECT jsonb_build_array(
                 (SELECT count(*) FROM app.owner_decisions WHERE workspace_id=:w),
                 (SELECT count(*) FROM app.quotes WHERE (workspace_id,request_id,request_revision)=(:w,:r,2)),
                 (SELECT count(*) FROM app.outbox_events WHERE workspace_id=:w
                   AND kind='SEND_QUOTE_TEXT' AND status='PENDING'))""",
                w=A,
                r=UUID(request),
            ) == [1, 1, 1]

    assert await withdrawal_fact(h, original["approval_id"]) == original_fact
    await assert_denial(
        auth, url + "/" + original["approval_id"], token, CONFIRM, 409, "STALE_STATE"
    )
    recorded = await request_withdrawals(h, request)
    assert recorded[0]["message"] == original_fact["message"] and recorded[0]["size_mm"] == 20
    if when == "none":
        assert len(recorded) == 1
        return
    revision, size = (1, 20) if when == "before-save" else (2, 28)
    assert [(row["message"], row["revision"], row["size_mm"]) for row in recorded] == [
        (original_fact["message"], 1, 20),
        (second, revision, size),
    ]
    await no_commercial_effect(h)
    if when == "before-open":
        later, claim = await new_revision_input(h, "Пересчитайте цену. Новый размер 32 мм.")
        model.values = {"approximate_size": "32 мм"}
        await run_turn(h, worker, claim)
        assert await save_revision_source(h, auth, original, token, later) == "3"
        opened = await owner_open(auth, url, token, "3")
        assert opened["can_resolve"] and opened == await owner_open(auth, url, token, "3")
        assert await request_withdrawals(h, request) == recorded
        await no_commercial_effect(h)


@pytest.mark.parametrize("withdrawal_first", [True, False], ids=["withdrawal-first", "open-first"])
async def test_first_withdrawal_serializes_with_open_and_replays(
    scheduling_pg, auth, withdrawal_first
):
    h = scheduling_pg
    await publish(h, contract())
    token = await sign_in(auth)
    cid, worker, model, _, request = await draft_for_size(h, auth, token, "20 mm", telegram=True)
    url = endpoint(cid, request)
    await asyncio.sleep(1.05)
    event = tg_reply(h, "Отзываю заявку.")
    receipt = await telegram_inbox(h, event)
    claim = await claim_job(h, receipt.job_id)
    command = {"expected_revision": "1"}

    if withdrawal_first:
        written, release = asyncio.Event(), asyncio.Event()

        async def hold_commit(point):
            if point == "process_before_commit":
                written.set()
                await release.wait()

        database = MessagingDatabase(h.runtime.engine, barrier=hold_commit)
        async with asyncio.TaskGroup() as tasks:
            inbox = tasks.create_task(database.process_inbox(claim))
            try:
                await asyncio.wait_for(written.wait(), 5)
                owner = tasks.create_task(auth.client.post(url, headers=token, json=command))
                await wait_for_blocked_transaction(h)
                assert not owner.done()
            finally:
                release.set()
        assert (
            owner.result().status_code == 409
            and owner.result().json()["error"]["code"] == "STALE_STATE"
        )
        assert (
            await scalar(h, "SELECT count(*) FROM app.approval_requests WHERE workspace_id=:w", w=A)
            == 0
        )
    else:
        opened_first = asyncio.Event()

        async def process_after_open():
            await opened_first.wait()
            return await h.kernel.process_inbox(claim)

        async with asyncio.TaskGroup() as tasks:
            inbox = tasks.create_task(process_after_open())
            async with owner_unit(h) as unit:
                opened = await ServiceRequestRepository(unit).approval_open(
                    BA, cid, UUID(request), OpenApproval(**command)
                )
                assert opened is not None and opened.can_resolve
                opened_first.set()
                await wait_for_blocked_transaction(h)
                assert not inbox.done()
        target = url + "/" + opened.approval_id
        closed = await owner_get(auth, target)
        assert (closed["status"], closed["can_resolve"], closed["decision"]) == (
            "STALE",
            False,
            None,
        )
        await assert_denial(auth, target, token, CONFIRM, 409, "STALE_STATE")

    result = inbox.result()
    assert result.code == "PROCESSED"
    recorded = await request_withdrawals(h, request)
    assert [
        (row["inbox"], row["message"], row["revision"], row["size_mm"]) for row in recorded
    ] == [(str(receipt.inbox_id), str(result.message_id), 1, 20)]
    source = await consumer(h, await turn_id(h, result.message_id))
    assert await h.kernel.enqueue_ai(source) is None
    async with restarted(h.adapter) as fresh:
        replay = await TelegramIngress(fresh.database, BOT).ingest_update(event, uuid4())
        assert replay.code == "DUPLICATE" and replay.inbox_id == receipt.inbox_id
        assert await fresh.database.enqueue_ai(source) is None
    assert await request_withdrawals(h, request) == recorded
    assert len(model.requests) == 1
    await assert_denial(auth, url, token, command, 409, "STALE_STATE")
    await no_commercial_effect(h)

    if withdrawal_first:
        message, new_claim = await new_revision_input(h, REPRICE)
        model.values = {"approximate_size": "2,8 см"}
        model.correction = True
        await run_turn(h, worker, new_claim)
        card = {"conversation_id": str(cid), "request_id": request}
        assert await save_revision_source(h, auth, card, token, message) == "2"
        assert (await owner_open(auth, url, token, "2"))["can_resolve"]
        await no_commercial_effect(h)


async def test_withdrawal_blocks_automatic_quote_from_fixed_terms(scheduling_pg, auth):
    h = scheduling_pg
    await publish(
        h, contract(price=FIXED, duration={"mode": "FIXED", "minutes": 90, "rule_note": None})
    )
    token = await sign_in(auth)
    cid, _, _, _, request = await draft_for_size(h, auth, token, "20 mm", telegram=True)
    url = f"{request_route(cid)}/{request}"
    _, claim = await new_revision_input(h, WITHDRAW)
    assert await h.kernel.enqueue_ai(claim) is None
    assessment = await request_assessment(auth, url + "/assessment", token)
    calculation = await price(auth, url + "/pricing", token)
    assert (
        assessment["occupied_minutes"] == 90
        and calculation["amount_minor"] == FIXED["amount_minor"]
    )
    assert (await owner_get(auth, url + "/quote"))["quote"] is None
    await no_commercial_effect(h)


async def show_withdrawn_approval(app, auth, card):
    root = Path(__file__).resolve().parents[1] / "frontend"
    app.mount("/", StaticFiles(directory=root / "dist", html=True))
    origin = auth.settings.auth_origins[0]
    password = auth.password.get_secret_value()
    payload = json.dumps(
        {
            "origin": origin,
            "login": LOGIN,
            "password": password,
            "workspace": str(A),
            "business": str(BA),
            "approval": card["approval_id"],
        }
    ).encode()
    server = uvicorn.Server(uvicorn.Config(app, lifespan="off", log_config=None, access_log=False))
    with socket.socket() as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("127.0.0.1", urlsplit(origin).port))
        listener.listen()
        serving = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            async with asyncio.timeout(5):
                while not server.started:
                    await asyncio.sleep(0.02)
            browser = await asyncio.create_subprocess_exec(
                "node",
                str(root / "e2e/m11-1b-withdrawal.mjs"),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env={key: value for key, value in os.environ.items() if key != "LD_PRELOAD"},
            )
            try:
                stdout, stderr = await asyncio.wait_for(browser.communicate(payload), 90)
            finally:
                if browser.returncode is None:
                    browser.kill()
                    await browser.wait()
        finally:
            server.should_exit = True
            await serving
    assert browser.returncode == 0, stderr.decode(errors="replace").replace(password, "[redacted]")
    rows = [json.loads(line) for line in stdout.splitlines()]
    assert {(row["profile"], row["phase"]) for row in rows} == {
        (profile, phase) for profile in ("desktop", "narrow") for phase in ("initial", "reload")
    }
    print(stdout.decode(), flush=True)


async def test_populated_upgrade_preserves_the_pending_card(scheduling_pg, auth):
    h = scheduling_pg
    url, card, token, _, _ = await pending(h, auth)
    target = url + "/" + card["approval_id"]
    await _migrate("downgrade", "0058")
    try:
        async with h.migrator.connect() as connection:
            await assert_schema(connection, "0058", "accepted_quote_turn_schema_profile")
        assert await owner_get(auth, target) == card
    finally:
        await _migrate("upgrade", "0059")
        try:
            async with h.migrator.connect() as connection:
                await assert_schema(connection, "0059", "client_request_withdrawal_schema_profile")
            assert await owner_get(auth, target) == card
        finally:
            await _migrate("upgrade", "0060")
    async with h.migrator.connect() as connection:
        await assert_current_schema(connection)
    await h.runtime.check()
    assert await owner_get(auth, target) == card
    assert await withdrawal_fact(h, card["approval_id"]) is None
    assert await owner_post(auth, target, token, CONFIRM) == await owner_get(auth, target)


async def test_withdrawal_wins_before_ai_and_a_late_timer(scheduling_pg, auth):
    h = scheduling_pg
    url, card, token, _, model = await pending(h, auth, timer=True)
    target = url + "/" + card["approval_id"]
    app_id = card["approval_id"]
    timer = await wait(h, card)
    event = tg_reply(h, WITHDRAW)
    receipt = await telegram_inbox(h, event)
    claim = await claim_job(h, receipt.job_id)
    assert await owner_get(auth, target) == card

    written, release = asyncio.Event(), asyncio.Event()

    async def before_commit(point):
        if point == "process_before_commit":
            written.set()
            await release.wait()

    intake = MessagingDatabase(h.runtime.engine, barrier=before_commit)
    async with asyncio.TaskGroup() as tasks:
        inbox = tasks.create_task(intake.process_inbox(claim))
        try:
            await asyncio.wait_for(written.wait(), 5)
            owner = tasks.create_task(auth.client.post(target, headers=token, json=CONFIRM))
            await wait_for_blocked_transaction(h)
            assert not owner.done()
        finally:
            release.set()
    assert owner.result().status_code == 409
    assert owner.result().json()["error"]["code"] == "STALE_STATE"
    message = inbox.result().message_id
    fact = await withdrawal_fact(h, app_id)
    assert (
        fact["inbox"],
        fact["message"],
        fact["request"],
        fact["revision"],
        fact["retired_by"],
    ) == (str(receipt.inbox_id), str(message), card["request_id"], 1, None)
    assert fact["version"] == await scalar(
        h,
        """SELECT platform.quote_hash(
      jsonb_build_array(m.version,platform.message_effective(m.workspace_id,m.id)))
      FROM app.messages m WHERE (m.workspace_id,m.id)=(:w,:m)""",
        w=A,
        m=message,
    )
    stale = await owner_get(auth, target)
    assert stale["status"] == "STALE" and not stale["can_resolve"] and stale["decision"] is None
    await assert_denial(auth, url, token, {"expected_revision": "1"}, 409, "STALE_STATE")
    assert (await telegram_inbox(h, event)).code == "DUPLICATE"

    source = await consumer(h, await turn_id(h, message))

    async def lost_ack(point):
        if point == "ai_enqueue_after_commit":
            raise SQLAlchemyError("synthetic lost enqueue ACK")

    with pytest.raises(SQLAlchemyError, match="lost enqueue ACK"):
        await MessagingDatabase(h.runtime.engine, barrier=lost_ack).enqueue_ai(source)
    async with restarted(h.adapter) as fresh:
        assert await fresh.database.enqueue_ai(source) is None
        with pytest.raises(MessagingError) as rejected:
            await fresh.database.enqueue_ai(source.model_copy(update={"claim_token": uuid4()}))
        assert rejected.value.code == Code.STALE_CLAIM
        await ready(h, timer["job_id"])
        async with at(h, timer["due_at"]):
            await fresh.database.execute_owner_decision_timer(await claim_job(h, timer["job_id"]))
    finished = await wait(h, card)
    assert finished["reminded_at"] is None and finished["status"] == "SUCCEEDED"
    assert await withdrawal_fact(h, app_id) == fact
    assert await owner_get(auth, target) == stale
    async with browser(auth.settings) as (_, client):
        fresh_owner = SimpleNamespace(client=client, password=auth.password)
        fresh_token = await sign_in(fresh_owner)
        await assert_denial(fresh_owner, target, fresh_token, CONFIRM, 409, "STALE_STATE")
    assert (
        await scalar(
            h,
            """SELECT count(*) FROM platform.ai_deliveries
      WHERE (workspace_id,source_job_id)=(:w,:id)""",
            w=A,
            id=source.job_id,
        )
        == 0
    )
    assert len(model.requests) == 1
    await no_commercial_effect(h)
    print("M11.1B-R1 withdrawal committed first; late OWNER 409; timer SUCCEEDED with zero marks")


async def test_owner_decision_wins_on_a_separate_connection(scheduling_pg, auth):
    h = scheduling_pg
    url, card, _, _, _ = await pending(h, auth)
    receipt = await telegram_inbox(h, tg_reply(h, WITHDRAW))
    claim = await claim_job(h, receipt.job_id)
    go = asyncio.Event()

    async def process_client():
        await go.wait()
        return await h.kernel.process_inbox(claim)

    async with asyncio.TaskGroup() as tasks:
        client = tasks.create_task(process_client())
        try:
            async with owner_unit(h) as owner:
                decision = await owner.approval_owner_decide(
                    BA,
                    UUID(card["conversation_id"]),
                    UUID(card["request_id"]),
                    UUID(card["approval_id"]),
                    CONFIRM | {"note": None},
                )
                go.set()
                await wait_for_blocked_transaction(h)
                assert not client.done()
        finally:
            go.set()
    assert client.result().code == "PROCESSED" and decision["status"] == "APPROVED"
    assert await withdrawal_fact(h, card["approval_id"]) is None
    assert await request_withdrawals(h, card["request_id"]) == []
    view = await owner_get(auth, url + "/" + card["approval_id"])
    assert view["status"] == "APPROVED" and view["decision"] == decision["decision"]
    print("M11.1B-R1 owner committed first; original decision remains APPROVED")


async def test_negated_quoted_forwarded_stale_and_foreign_input_leaves_approval_open(
    scheduling_pg, auth
):
    h = scheduling_pg
    url, card, token, _, _ = await pending(h, auth)
    for message, extras in (
        ("Спасибо, я подумаю.", {}),
        ("Я не отзываю заявку.", {}),
        ("«Отзываю заявку»", {}),
        (WITHDRAW, {"entities": [{"type": "blockquote", "offset": 0, "length": len(WITHDRAW)}]}),
        (
            WITHDRAW,
            {
                "forward_origin": {
                    "type": "hidden_user",
                    "sender_user_name": "Синтетический клиент",
                    "date": 1,
                }
            },
        ),
        (WITHDRAW, {"date": int(datetime.fromisoformat(card["created_at"]).timestamp()) - 2}),
    ):
        assert (await new_reply(h, message, **extras)).code == "PROCESSED"
    foreign_chat = str(int(h.intake_scope["chat"]) + 17)
    assert (await new_reply(h, WITHDRAW, chat=foreign_chat)).code == "PROCESSED"
    legacy = await telegram_inbox(h, tg_reply(h, WITHDRAW), legacy_projection=True)
    assert (await process(h, legacy)).code == "PROCESSED"
    external = "m11-withdrawal-other-workspace"
    await scalar(
        h,
        "SELECT platform.initialize_telegram_connection(:w,:b,:bot,:ext,:owner,CAST(:obs AS jsonb))",
        w=B,
        b=BB,
        bot=BOT,
        ext=external,
        owner=OWNER,
        obs=json.dumps(observed(external_connection_id=external)),
    )
    other_workspace = await telegram_inbox(
        h, tg_reply(h, WITHDRAW, business_connection_id=external)
    )
    assert other_workspace.workspace_id == B
    assert (await process(h, other_workspace)).code == "PROCESSED"
    assert await withdrawal_fact(h, card["approval_id"]) is None
    target = url + "/" + card["approval_id"]
    assert await owner_get(auth, target) == card
    assert (await owner_post(auth, target, token, CONFIRM))["status"] == "APPROVED"


async def test_two_works_make_a_generic_withdrawal_ambiguous(scheduling_pg, auth):
    h = scheduling_pg
    url, first, token, worker, model = await pending(h, auth)
    cid = first["conversation_id"]
    model.values = {
        "idea": "bird",
        "placement": "shoulder",
        "approximate_size": "21 mm",
        "style": "linework",
    }
    model.switch = True
    await next_turn(h, worker, "Separate bird shoulder, 21 mm, linework")
    second_id = await create_draft(auth, cid, token, await summary(h, cid))
    second_url = endpoint(cid, second_id)
    second = await owner_open(auth, second_url, token)
    assert second["can_resolve"]
    assert (await new_reply(h, WITHDRAW)).code == "PROCESSED"
    for route, card in ((url, first), (second_url, second)):
        assert await withdrawal_fact(h, card["approval_id"]) is None
        assert await owner_get(auth, route + "/" + card["approval_id"]) == card


@pytest.mark.parametrize("same_message", [True, False], ids=["one-message", "one-turn"])
async def test_an_independent_question_still_enters_the_normal_turn(
    scheduling_pg, auth, same_message
):
    h = scheduling_pg
    url, card, _, _, _ = await pending(h, auth)
    question = "А где находится студия?"
    phrase = WITHDRAW + " " + question if same_message else WITHDRAW
    withdrawn = await new_reply(h, phrase)
    turn = await turn_id(h, withdrawn.message_id)
    if not same_message:
        second = await new_reply(h, question)
        assert await turn_id(h, second.message_id) == turn
    assert await withdrawal_fact(h, card["approval_id"]) is not None
    assert (await owner_get(auth, url + "/" + card["approval_id"]))["status"] == "STALE"
    source = await consumer(h, turn)
    job = await h.kernel.enqueue_ai(source)
    assert job is not None
    assert (
        await scalar(
            h,
            """SELECT count(*) FROM platform.messaging_jobs
        WHERE (workspace_id,id,turn_id,step,status)=(:w,:id,:turn,'AI_GENERATE','READY')""",
            w=A,
            id=job,
            turn=turn,
        )
        == 1
    )


class ForgedWithdrawal(m11_a1.A1Model):
    async def prepare_request(self, request):
        if not any(
            item.get("text") == "Увидел, спасибо."
            for message in request.request.messages
            if message.role == "user"
            for item in json.loads(message.text).get("current", [])
        ):
            return await super().prepare_request(request)
        result = {
            "kind": "handoff",
            "text": None,
            "reason": "CLIENT_WITHDRAWAL",
            "intake": {
                "service_id": None,
                "category": "FAQ_ONLY",
                "switch_request": False,
                "facts": [],
            },
        }
        self.answer = validate_conversation_result(request.config, result)
        self.requests.append(request)
        return AdapterResponse(kind="OUTPUT", output_json=json.dumps(result))


async def test_a_v9_handoff_does_not_authorize_withdrawal(scheduling_pg, auth, monkeypatch):
    h = scheduling_pg
    monkeypatch.setattr(m11_a1, "A1Model", ForgedWithdrawal)
    bundle = configured_terms("FIXED_DEPOSIT", MANUAL, amount=50_000)
    async with journey(h, auth, monkeypatch, bundle, paid=False) as session:
        work = await photo_request(h, session)
        url, card = await pending_decision(session, work)
        start = await session.start()
        worker, model = start()
        await session.send(reply(100003, 503, "Увидел, спасибо."))
        jobs = await drain_owner_wait(h, worker)
        assert len(model.requests) == 1 and model.answer.reason == "CLIENT_WITHDRAWAL"
        assert any(job["step"] == "AI_GENERATE" and job["status"] == "DEAD" for job in jobs)
        assert not session.wire.sent and await withdrawal_fact(h, card["approval_id"]) is None
        assert await owner_get(session.owner, url) == card


async def test_fully_handled_v9_turn_uses_neither_model_nor_embeddings(
    scheduling_pg, auth, monkeypatch
):
    h = scheduling_pg
    bundle = configured_terms("FIXED_DEPOSIT", MANUAL, amount=50_000)
    async with journey(h, auth, monkeypatch, bundle, paid=False) as session:
        work = await photo_request(h, session)
        url, card = await pending_decision(session, work)
        start = await session.start()
        worker, model = start()
        before = len(session.embeddings.requests)
        await session.send(reply(100003, 503, WITHDRAW))
        jobs = await drain_owner_wait(h, worker)
        view = await owner_get(session.owner, url)
        assert view["status"] == "STALE" and view["decision"] is None and not view["can_resolve"]
        assert all(job["status"] == "SUCCEEDED" for job in jobs)
        assert len(model.requests) == 0 and len(session.embeddings.requests) == before
        assert await withdrawal_fact(h, card["approval_id"]) is not None
        assert not session.wire.sent and not session.shop.requests
        await no_commercial_effect(h)
        if os.environ.get("ASM_M11_WITHDRAWAL_BROWSER") == "1":
            await show_withdrawn_approval(session.app, auth, card)
