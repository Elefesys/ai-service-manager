"""M11.2B D2 on real PostgreSQL, through expiry and one paid visit."""

import asyncio
import re
from contextlib import AsyncExitStack
from datetime import UTC, datetime, time, timedelta
from types import SimpleNamespace

import httpx
import m11_1b_fixtures
import m11_a1
import pytest
from m7_scheduling_fixtures import Work
from m8_payment_obligation_fixtures import fixed_price, terms
from m11_1b_fixtures import journey
from m11_2a_d1 import CHAT_B, PRICE, accepted_message, agree, deliveries, follow, photo_to_quote
from m11_2a_d1_fixtures import (
    SECOND_EXTERNAL,
    SECOND_PHOTO,
    Wire,
    provision_second_route,
    ready_choices,
)
from m11_2b_d2_fixtures import (
    LIST_AFTER_1715,
    Model,
    admit,
    browser,
    compete,
    confirmation_context,
    record,
    restart,
    selection_receipt,
    setup_d2,
    trace_paid_confirmation,
    wait_expiry,
    wall,
)
from m11_a1 import LIST_REQUEST, PHOTO, TEXT, ZONE, resume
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
from m11_a1_fixtures import counts, drain, paid_visit, verified_payment
from test_m2_1_postgres import query
from test_m2_3_db_postgres import CLIENT, EXTERNAL
from test_m3_1_native_context_postgres import scalar
from test_m6_agent_intents_postgres import FLOWER
from test_m6_owner_decisions_postgres import owner_get
from test_m7_scheduling_holds_postgres import command_http
from test_m7_scheduling_owner_day_postgres import day_route
from test_m8_payment_reconciliation_postgres import inbox, notify
from test_tenancy_postgres import BA, A

pytestmark = pytest.mark.integration
DEPOSIT = 50_000


async def prepare_clients(h, s):
    a = SimpleNamespace(
        cid=s.cid, chat=CLIENT, external=EXTERNAL, resumed=s.resumed, start=await s.start()
    )
    base, _ = a.start()
    b = SimpleNamespace(
        chat=CHAT_B, external=SECOND_EXTERNAL, connection=await provision_second_route(h)
    )
    await s.send(follow(b, 100002, 601, "Здравствуйте, хочу записаться к мастеру."))
    assert all(job["status"] == "SUCCEEDED" for job in await drain(h, s.delivery_worker()))
    [remote] = await query(
        h,
        """SELECT id,client_id FROM app.conversations
        WHERE (workspace_id,business_id,connection_id,provider_chat_id)=(:w,:b,:c,:chat)""",
        w=A,
        b=BA,
        c=b.connection,
        chat=b.chat,
    )
    b.cid = remote["id"]
    b.resumed = await resume(s.owner, s.token, b.cid)
    assert str(remote["client_id"]) == b.resumed["client_id"] != a.resumed["client_id"]
    b_start = await admit(h, s, b, base)

    def fern_start():
        worker, model = b_start()
        model.values = FLOWER | {"idea": "fern"}
        return worker, model

    b.start = fern_start
    await photo_to_quote(h, s, a, follow(a, 100003, 502, TEXT, photo=PHOTO))
    await photo_to_quote(
        h, s, b, follow(b, 100004, 602, TEXT.replace("flower", "fern"), photo=SECOND_PHOTO)
    )
    before_consent = await counts(h)
    assert before_consent["quotes"] == 2 and a.consent != b.consent and len(s.wire.accepted) == 2
    assert all(
        before_consent[key] == 0
        for key in (
            "quote_acceptances",
            "service_orders",
            "service_sessions",
            "reservation_holds",
            "appointments",
            "payment_checkout_attempts",
            "payment_movements",
        )
    )
    # Telegram occurrence time has second precision.
    await asyncio.sleep(1.01)
    for customer, update, message in ((a, 100005, 503), (b, 100006, 603)):
        customer.start = await admit(h, s, customer, base)
        await agree(h, s, customer, follow(customer, update, message, customer.consent))
    a.connection = await scalar(
        h,
        "SELECT connection_id FROM app.conversations WHERE (workspace_id,id)=(:w,:c)",
        w=A,
        c=a.cid,
    )
    assert a.connection != b.connection and a.session != b.session
    return a, b, base


async def use_new_admission(h, s, client, base):
    [old] = await query(
        h,
        """SELECT id,max_calls,revoked_at,
           platform.portfolio_session_usage(workspace_id,business_id,id) AS usage
         FROM platform.portfolio_ai_sessions WHERE (workspace_id,id)=(:w,:s)""",
        w=A,
        s=client.worker.ai.settings.session_id,
    )
    assert old["max_calls"] == 4 and old["usage"]["calls"] == 4 and old["revoked_at"] is None
    start = await admit(h, s, client, base)
    client.worker, _ = start()
    settings = client.worker.ai.settings
    assert settings.session_id != old["id"] and settings.conversation_id == client.cid
    record(
        "admission",
        client=client.resumed["client_id"],
        from_session=dict(old),
        to_session=settings.session_id,
    )


async def action_for(h, client, event, jobs):
    update = str(event["update_id"])
    rows = await query(
        h,
        """
        SELECT a.run_id,a.intent,a.phase,a.source_message_id,a.source_version,a.selection,
               a.option_id,a.result,a.outbox_id,i.id AS inbox,i.status AS inbox_status,
               u.id AS telegram_receipt,box.status AS delivery_status,outgoing.text
        FROM platform.telegram_update_receipts u JOIN platform.inbox_events i ON (i.workspace_id,i.id)=(u.workspace_id,u.inbox_id)
        JOIN platform.scheduling_turn_actions a ON (a.workspace_id,a.source_message_id)=(i.workspace_id,i.message_id)
        LEFT JOIN app.outbox_events box ON (box.workspace_id,box.id)=(a.workspace_id,a.outbox_id)
        LEFT JOIN app.messages outgoing ON (outgoing.workspace_id,outgoing.id)=(box.workspace_id,box.message_id)
        WHERE (u.workspace_id,u.update_id,a.conversation_id)=(:w,:u,:c)""",
        w=A,
        u=update,
        c=client.cid,
    )
    if len(rows) != 1:
        record(
            "action_missing",
            update=update,
            conversation=client.cid,
            rows=len(rows),
            jobs=[dict(job) for job in jobs[-8:]],
        )
    [action] = rows
    assert (action["phase"], action["inbox_status"]) == ("DONE", "PROCESSED")
    record(
        "action",
        update=update,
        conversation=client.cid,
        outcome=action["result"]["outcome"],
        **{
            key: action[key]
            for key in (
                "run_id",
                "source_message_id",
                "source_version",
                "inbox",
                "telegram_receipt",
                "outbox_id",
                "delivery_status",
            )
        },
    )
    return action


async def turn(h, s, client, event):
    await s.send(event)
    jobs = await drain(h, client.worker, before_reminder=True)
    return await action_for(h, client, event, jobs)


async def offer(h, s, client, action):
    delivered = await accepted_message(h, s, client, action["outbox_id"])
    data = action["result"]["offer"]
    codes = re.findall(r"^(S-[A-Z0-9]{6}) ·", delivered["text"], re.M)
    options = {item["code"]: item for item in data["options"]}
    assert codes and set(codes) == set(options)
    [bounds] = await query(
        h,
        """SELECT id,resource_id,policy_id,local_date,client_id,conversation_id,session_id,
          expires_at,clock_timestamp() AS checked_at FROM app.availability_offers
          WHERE (workspace_id,id)=(:w,:f)""",
        w=A,
        f=data["offer_id"],
    )
    policy = s.published["schedule_policy"]
    assert (bounds["resource_id"], bounds["policy_id"]) == (policy["resource_id"], policy["id"])
    assert tuple(
        str(bounds[key]) for key in ("client_id", "conversation_id", "session_id")
    ) == tuple(client.selection[key] for key in ("client_id", "conversation_id", "session_id"))
    assert bounds["checked_at"] < bounds["expires_at"] and data["timezone"] == ZONE.key
    assert action["selection"] == client.selection and delivered["text"] == action["text"]
    by_time = {}
    for code in codes:
        item = options[code]
        start, end, busy_start, busy_end = [
            datetime.fromisoformat(item[key]).astimezone(ZONE)
            for key in (
                "visit_start",
                "visit_end",
                "busy_start",
                "busy_end",
            )
        ]
        assert (end - start, start - busy_start, busy_end - end) == (
            timedelta(minutes=65),
            timedelta(minutes=10),
            timedelta(minutes=5),
        )
        assert f"{code} · {start:%d.%m.%Y %H:%M %z} — {end:%d.%m.%Y %H:%M %z}" in delivered["text"]
        by_time[start.strftime("%H:%M")] = item
    record(
        "offer",
        **dict(bounds),
        outcome=action["result"]["outcome"],
        run=action["run_id"],
        source=action["source_message_id"],
        provider_message=delivered["provider_message_id"],
        outbox=delivered["outbox"],
        times=by_time,
        text=delivered["text"],
    )
    return SimpleNamespace(**dict(bounds), slots=by_time, delivered=delivered)


def choice(client, option, update, message):
    return follow(client, update, message, f"Выбираю {option['code']}")


async def allocations(h):
    return [
        dict(row)
        for row in await query(
            h,
            """SELECT id AS allocation_id,resource_id,session_id,kind,
         lower(occupied) AS busy_start,upper(occupied) AS busy_end,released_at,release_reason
       FROM app.resource_allocations WHERE workspace_id=:w ORDER BY id""",
            w=A,
        )
    ]


async def hold(h, s, client, action, option):
    result = action["result"]
    assert (result["outcome"], str(action["option_id"]), action["selection"]) == (
        "HELD",
        option["option_id"],
        client.selection,
    )
    [checkout] = await query(
        h,
        """SELECT h.id AS hold_id,h.option_id,h.allocation_id,h.session_id,
          h.created_at,h.expires_at,p.id AS obligation_id,p.acceptance_id,p.quote_id,p.order_id,p.mode,
          p.price_minor,p.amount_minor,p.currency,a.id AS attempt_id,a.provider_id,a.outbox_id,
          a.status,a.provider_status,a.client_id,a.conversation_id
        FROM app.reservation_holds h JOIN app.payment_obligations p ON (p.workspace_id,p.session_id)=(h.workspace_id,h.session_id)
        JOIN app.payment_checkout_attempts a ON (a.workspace_id,a.obligation_id,a.hold_id)=(p.workspace_id,p.id,h.id)
        WHERE (h.workspace_id,h.id)=(:w,:id)""",
        w=A,
        id=result["hold_id"],
    )
    assert (
        checkout["price_minor"],
        checkout["amount_minor"],
        checkout["currency"],
        checkout["mode"],
    ) == (
        PRICE,
        DEPOSIT,
        "RUB",
        "FIXED_DEPOSIT",
    )
    fields = client.selection | {
        "acceptance_id": client.agreement["acceptance_id"],
        "option_id": option["option_id"],
        "hold_id": result["hold_id"],
        "allocation_id": result["allocation_id"],
    }
    assert all(str(checkout[key]) == fields[key] for key in fields if key in checkout)
    assert checkout["expires_at"] == datetime.fromisoformat(result["expires_at"])
    assert checkout["expires_at"] - checkout["created_at"] == timedelta(minutes=3)
    assert (checkout["status"], checkout["provider_status"]) == ("READY", "pending")
    [provider] = [row for row in s.shop.objects.values() if row["id"] == checkout["provider_id"]]
    assert provider["amount"] == {"value": "500.00", "currency": "RUB"}
    link = s.shop.payment_view(provider)["confirmation"]["confirmation_url"]
    [sent] = [row for row in await deliveries(h) if row["outbox"] == checkout["outbox_id"]]
    assert (sent["kind"], sent["status"], sent["job_status"], sent["attempt_count"]) == (
        "SEND_PAYMENT_LINK",
        "SENT",
        "SUCCEEDED",
        1,
    )
    assert (sent["conversation_id"], sent["provider_chat_id"], sent["external_connection_id"]) == (
        client.cid,
        client.chat,
        client.external,
    )
    [payload] = [
        post
        for post, ack in s.wire.accepted
        if str(ack["message_id"]) == sent["provider_message_id"]
    ]
    assert sent["text"].endswith("[скрыта]") and "Предоплата 500 ₽" in sent["text"]
    matches_checkout = payload == {
        "chat_id": client.chat,
        "business_connection_id": client.external,
        "text": sent["text"].removesuffix("[скрыта]") + link,
    }
    assert matches_checkout, (
        "The accepted payment text or its recipient differs from the intended checkout"
    )
    assert sum(link in post["text"] for post, _ in s.wire.accepted) == 1
    assert not any(post["text"].startswith("Запись подтверждена") for post, _ in s.wire.accepted)
    [occupancy] = [
        row for row in await allocations(h) if row["allocation_id"] == checkout["allocation_id"]
    ]
    assert occupancy["kind"] == "HOLD" and not occupancy["released_at"]
    assert all(
        occupancy[key] == datetime.fromisoformat(option[key]) for key in ("busy_start", "busy_end")
    )
    record(
        "hold",
        checkout=dict(checkout),
        allocation=occupancy,
        delivery=sent["provider_message_id"],
        outbox=sent["outbox"],
        clock=await scalar(h, "SELECT clock_timestamp()"),
        counts=await counts(h),
    )
    return dict(checkout)


def interval(day, start, end):
    return {
        name: datetime.combine(day, time.fromisoformat(clock), ZONE).isoformat()
        for name, clock in (("start", start), ("end", end))
    }


async def block(h, s, day, a_hold, a_work):
    initial = await allocations(h)
    endpoint = day_route().removesuffix("/day") + "/blocks"
    response = await command_http(
        s.owner, s.token, endpoint, "d2-overlap-a-buffer", interval(day, "17:05", "17:10")
    )
    record("block_overlap", status=response.status_code, result=response.json(), prior=initial)
    assert response.status_code == 409 and response.json()["error"] == {
        "code": "CALENDAR_CONFLICT",
        "affected": [{"kind": "HOLD", "id": str(a_hold["hold_id"])}],
    }
    assert await allocations(h) == initial
    still_held = await owner_get(s.owner, a_work.booking_url())
    assert (still_held["booking"]["hold_id"], still_held["booking"]["outcome"]) == (
        str(a_hold["hold_id"]),
        "HELD",
    )
    assert datetime.fromisoformat(still_held["booking"]["expires_at"]) == a_hold["expires_at"]
    response = await command_http(
        s.owner, s.token, endpoint, "d2-block-touching", interval(day, "17:10", "17:30")
    )
    block = response.json()
    record("block_accepted", status=response.status_code, result=block)
    assert response.status_code == 200 and block["outcome"] == "BLOCKED"
    rows = await allocations(h)
    assert rows[0] == initial[0] and len(rows) == 2
    [blockrow] = [row for row in rows if row["kind"] == "BLOCK"]
    assert str(blockrow["allocation_id"]) == block["block_id"] and not blockrow["released_at"]
    assert (wall(blockrow["busy_start"]), wall(blockrow["busy_end"])) == ("17:10", "17:30")
    assert initial[0]["busy_end"] == blockrow["busy_start"]
    return blockrow


def conflict(client, action, result, chosen, forbidden_ids):
    assert action["result"]["outcome"] == "OPTION_UNAVAILABLE"
    assert (
        str(action["option_id"]) == chosen["option_id"] and action["selection"] == client.selection
    )
    text = result.delivered["text"]
    assert text.startswith("Это время уже занято") and "«fern»" in text and "«flower»" not in text
    assert all(str(value) not in text for value in forbidden_ids)


async def apply_payment(h, s, auth, client, checkout, option, a_provider):
    [provider] = [row for row in s.shop.objects.values() if row["id"] == checkout["provider_id"]]
    # Only B's object changes in the shop simulator.
    captured = datetime.now(UTC)
    assert captured < checkout["expires_at"]
    provider.update(status="succeeded", paid=True, captured_at=captured.isoformat())
    trusted = httpx.ASGITransport(app=s.app, client=("185.71.76.8", 32123))
    webhook = await s.stack.enter_async_context(
        httpx.AsyncClient(transport=trusted, base_url=auth.settings.auth_origins[0])
    )
    before = await counts(h)
    assert (
        before["payment_movements"]
        == before["appointments"]
        == before["fiscal_receipt_obligations"]
        == 0
    )
    checks_before = list(s.shop.verified_gets)
    assert all(check == ("payments", a_provider) for check in checks_before)
    assert await notify(webhook, provider["id"]) == 200
    notice = await inbox(h, provider["id"])
    assert (notice["status"], notice["attempts"]) == ("READY", 0)
    assert await counts(h) == before and s.shop.verified_gets == checks_before
    payment_b = ("payments", provider["id"])
    async with asyncio.timeout(5):
        while payment_b not in s.shop.verified_gets:
            assert await s.reconciliation.run_once()
    assert s.shop.verified_gets.count(payment_b) == 1
    assert all(check in (payment_b, ("payments", a_provider)) for check in s.shop.verified_gets)
    movement = await verified_payment(h, provider["id"])
    assert movement["attempt_id"] == checkout["attempt_id"]
    after_get = await counts(h)
    assert (
        after_get["payment_movements"] == 1
        and after_get["appointments"] == after_get["fiscal_receipt_obligations"] == 0
    )
    record(
        "verified_get",
        inbox=dict(await inbox(h, provider["id"])),
        movement=dict(movement),
        captured=captured,
        observed_payments=list(s.shop.verified_gets),
        counts=after_get,
        context=await confirmation_context(h, client.cid),
    )
    jobs = await drain(h, client.worker, before_reminder=True)
    visit, receipt = await paid_visit(h, s.wire, checkout, movement, option, jobs[-8:])
    confirmation = await accepted_message(h, s, client, visit["outbox_id"])
    assert confirmation["kind"] == "SEND_PAID_HOLD_CONFIRMATION"
    record(
        "paid",
        visit={key: value for key, value in visit.items() if key != "confirmation"},
        receipt=dict(receipt),
        delivery=confirmation["provider_message_id"],
        clock=await scalar(h, "SELECT clock_timestamp()"),
    )
    return webhook, jobs, visit, receipt


async def replay(h, s, a, b, events, webhook, provider, jobs):
    before = (
        await counts(h),
        await allocations(h),
        await deliveries(h),
        dict(await inbox(h, provider)),
    )
    effects = (
        list(s.wire.calls),
        list(s.wire.accepted),
        list(s.shop.requests),
        list(s.shop.verified_gets),
        list(s.wire.trace),
        len(s.embeddings.requests),
    )
    async with AsyncExitStack() as stack:
        workers = [restart(h, s, c.worker, stack, f"d2-restart-{i}") for i, c in enumerate((a, b))]
        for event in events:
            await s.send(event)
        assert await notify(webhook, provider) == 200
        for worker, model in workers:
            assert await drain(h, worker, before_reminder=True) == jobs
            assert not model.requests
    assert before == (
        await counts(h),
        await allocations(h),
        await deliveries(h),
        dict(await inbox(h, provider)),
    )
    assert effects == (
        s.wire.calls,
        s.wire.accepted,
        s.shop.requests,
        s.shop.verified_gets,
        s.wire.trace,
        len(s.embeddings.requests),
    )
    assert all(job["status"] != "DEAD" for job in jobs)
    record(
        "replayed",
        updates=[event["update_id"] for event in events],
        workers=[w.worker_id for w, _ in workers],
        counts=before[0],
        payment_inbox=before[3],
        accepted=len(s.wire.accepted),
        posts=sum(method == "POST" for method, *_ in s.shop.requests),
        gets=len(s.shop.verified_gets),
        jobs={
            status: sum(job["status"] == status for job in jobs)
            for status in ("READY", "SUCCEEDED", "DEAD")
        },
        outbox=[dict(row) | {"text": "[redacted]"} for row in before[2]],
    )


async def show_owner(h, s, auth, a, b, a_hold, b_hold, visit, blockrow, day):
    a_work, b_work = Work(a.url, a.agreement), Work(b.url, b.agreement)
    calendar = await owner_get(s.owner, day_route(day))
    owner_a = await owner_get(s.owner, a_work.booking_url())
    owner_b = await owner_get(s.owner, b_work.booking_url())
    record("owner", calendar=calendar, booking_a=owner_a, booking_b=owner_b)
    old, booked = owner_a["booking"], owner_b["booking"]
    assert (old["outcome"], old["hold_id"]) == ("EXPIRED", str(a_hold["hold_id"]))
    assert (booked["outcome"], booked["appointment_id"], booked["hold_id"]) == (
        "CONFIRMED",
        str(visit["appointment_id"]),
        str(b_hold["hold_id"]),
    )
    rows = {entry["kind"]: entry for entry in calendar["entries"]}
    assert len(calendar["entries"]) == 2 and set(rows) == {"BLOCK", "APPOINTMENT"}
    assert rows["BLOCK"]["block_id"] == str(blockrow["allocation_id"])
    assert rows["APPOINTMENT"]["booking"] == booked
    assert rows["APPOINTMENT"]["selection"] == {
        k: v for k, v in b.selection.items() if k not in ("workspace_id", "business_id")
    }
    reports = await browser(
        s.app,
        auth,
        {
            "workspace": A,
            "business": BA,
            "timezone": ZONE.key,
            "day": day,
            "block": blockrow["allocation_id"],
            "a": a.selection | {"hold": a_hold["hold_id"]},
            "b": b.selection | {"appointment": visit["appointment_id"]},
        },
    )
    assert len(reports) == 4
    assert {(row["width"], row["height"], row["phase"]) for row in reports} == {
        (w, h, p) for w, h in ((1280, 720), (393, 727)) for p in ("initial", "reload")
    }


@pytest.mark.asyncio
async def test_m11_2b_d2(scheduling_pg, auth, monkeypatch):
    h = scheduling_pg
    wire = Wire()
    monkeypatch.setattr(m11_1b_fixtures, "Wire", lambda: wire)
    monkeypatch.setattr(m11_1b_fixtures, "setup", setup_d2)
    monkeypatch.setattr(m11_a1, "A1Model", lambda route: Model(route, wire.trace))
    async with journey(
        h, auth, monkeypatch, terms("FIXED_DEPOSIT", fixed_price(PRICE), amount=DEPOSIT), paid=True
    ) as s:
        a, b, base = await prepare_clients(h, s)
        ai = await turn(h, s, a, follow(a, 100007, 504, LIST_REQUEST))
        bi = await turn(h, s, b, follow(b, 100008, 604, LIST_AFTER_1715))
        first = await offer(h, s, a, ai)
        second = await offer(h, s, b, bi)
        day = first.local_date
        assert day == second.local_date and len(wire.accepted) == 4
        assert await allocations(h) == []
        totals = await counts(h)
        assert all(
            totals[key] == 0
            for key in (
                "reservation_holds",
                "payment_obligations",
                "payment_checkout_attempts",
                "appointments",
            )
        )
        a16, b1715 = first.slots["16:00"], second.slots["17:15"]
        assert a16["visit_end"] < b1715["visit_start"] and a16["busy_end"] > b1715["busy_start"]
        assert (
            wall(a16["busy_start"]),
            wall(a16["busy_end"]),
            wall(b1715["busy_start"]),
            wall(b1715["busy_end"]),
        ) == (
            "15:50",
            "17:10",
            "17:05",
            "18:25",
        )
        ca, cb = choice(a, a16, 100009, 505), choice(b, b1715, 100010, 605)
        originals = {a.connection: a.worker, b.connection: b.worker}
        await asyncio.gather(s.send(ca), s.send(cb))
        ready = await ready_choices(h, h.kernel, originals)
        runs, overlap = await compete(h, s, originals, ready)
        jobs = await drain(h, a.worker, before_reminder=True)
        aa = await action_for(h, a, ca, jobs)
        bb = await action_for(h, b, cb, jobs)
        assert (aa["run_id"], bb["run_id"]) == runs
        for action, key, expected in (
            (aa, "holder_xid", "HELD"),
            (bb, "waiter_xid", "OPTION_UNAVAILABLE"),
        ):
            saved = await selection_receipt(h, action)
            assert (saved["xid"], saved["outcome"]) == (overlap[key], expected)
        a_hold = await hold(h, s, a, aa, a16)
        alternatives = await offer(h, s, b, bb)
        private_a = (
            a.cid,
            a.resumed["client_id"],
            a.quote["code"],
            a_hold["hold_id"],
            a_hold["provider_id"],
        )
        conflict(b, bb, alternatives, b1715, private_a)
        assert set(alternatives.slots) == {"17:30", "17:45"}
        one = await counts(h)
        assert (
            one["reservation_holds"],
            one["payment_checkout_attempts"],
            one["appointments"],
        ) == (1, 1, 0)
        assert len(wire.accepted) == 6 and len(s.shop.objects) == 1

        a_work = Work(a.url, a.agreement)
        blockrow = await block(h, s, day, a_hold, a_work)
        await use_new_admission(h, s, b, base)
        b1730 = alternatives.slots["17:30"]
        old = choice(b, b1730, 100011, 606)
        rejected = await turn(h, s, b, old)
        await selection_receipt(h, rejected)
        still_free = await offer(h, s, b, rejected)
        conflict(b, rejected, still_free, b1730, (*private_a, blockrow["allocation_id"]))
        assert set(still_free.slots) == {"17:45"}
        assert datetime.fromisoformat(b1730["busy_start"]) < blockrow["busy_end"]
        assert datetime.fromisoformat(b1730["visit_start"]) == blockrow["busy_end"]
        assert len(s.shop.objects) == 1 and len(await allocations(h)) == 2

        before = await offer(h, s, b, await turn(h, s, b, follow(b, 100012, 607, LIST_REQUEST)))
        assert before.checked_at < a_hold["expires_at"]
        assert "16:00" not in before.slots and "17:30" not in before.slots
        pre_expiry = await allocations(h)
        assert not pre_expiry[0]["released_at"]
        await wait_expiry(h, a_hold["expires_at"])
        assert await allocations(h) == pre_expiry
        await use_new_admission(h, s, b, base)
        fresh = await offer(h, s, b, await turn(h, s, b, follow(b, 100013, 608, LIST_REQUEST)))
        assert fresh.id != before.id and fresh.checked_at >= a_hold["expires_at"]
        assert "17:30" not in fresh.slots and await allocations(h) == pre_expiry
        b16 = fresh.slots["16:00"]
        assert b16["option_id"] != a16["option_id"] and b16["code"] != a16["code"]
        assert all(b16[k] == a16[k] for k in ("visit_start", "visit_end", "busy_start", "busy_end"))
        fresh_choice = choice(b, b16, 100014, 609)
        picked = await turn(h, s, b, fresh_choice)
        await selection_receipt(h, picked)
        b_hold = await hold(h, s, b, picked, b16)
        assert (
            b_hold["hold_id"] != a_hold["hold_id"]
            and b_hold["provider_id"] != a_hold["provider_id"]
        )
        expired, kept, new = await allocations(h)
        assert kept == blockrow and expired["allocation_id"] == a_hold["allocation_id"]
        assert (
            expired["release_reason"] == "EXPIRED"
            and expired["released_at"] >= a_hold["expires_at"]
        )
        assert new["allocation_id"] == b_hold["allocation_id"] and new["kind"] == "HOLD"
        record("reclaimed", expired=expired, block=kept, held=new)

        with monkeypatch.context() as trace:
            trace_paid_confirmation(h, s, trace)
            webhook, jobs, visit, fiscal = await apply_payment(
                h, s, auth, b, b_hold, b16, a_hold["provider_id"]
            )
        assert fiscal["amount_minor"] == DEPOSIT and len(wire.accepted) == 11
        assert [(method, path) for method, path, *_ in s.shop.requests] == [
            ("GET", "/v3/payments"),
            ("POST", "/v3/payments"),
            ("POST", "/v3/payments"),
        ]
        [unpaid] = [
            payment for payment in s.shop.objects.values() if payment["id"] == a_hold["provider_id"]
        ]
        assert unpaid["status"] == "pending" and not unpaid["paid"]
        assert (await allocations(h))[:2] == [expired, kept]
        await replay(h, s, a, b, (ca, cb, old, fresh_choice), webhook, b_hold["provider_id"], jobs)
        await show_owner(h, s, auth, a, b, a_hold, b_hold, visit, blockrow, day)
