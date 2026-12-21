"""M11.2A D1. Two real Telegram journeys at the same PostgreSQL resource."""

import asyncio
import json
import re
from contextlib import AsyncExitStack
from datetime import datetime, timedelta
from types import SimpleNamespace

import m11_1b_fixtures
import m11_a1
import pytest
from m7_scheduling_fixtures import Work
from m8_payment_obligation_fixtures import fixed_price, terms
from m11_1b_fixtures import journey
from m11_2a_d1_fixtures import (
    SECOND_EXTERNAL,
    SECOND_PHOTO,
    Model,
    Wire,
    browser,
    compete,
    digest,
    inbound,
    provision_second_route,
    ready_choices,
    record,
    start_worker,
)
from m11_a1 import KNOWLEDGE, LIST_REQUEST, PHOTO, TEXT, ZONE, resume, runtime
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
from m11_a1_fixtures import counts, drain, scheduling_action
from test_m2_1_postgres import query
from test_m2_3_db_postgres import CLIENT, EXTERNAL
from test_m6_agent_intents_postgres import FLOWER
from test_m6_owner_decisions_postgres import owner_get
from test_m6_quote_delivery_postgres import delivery
from test_m6_service_requests_api_postgres import route
from test_m7_scheduling_owner_day_postgres import day_route
from test_tenancy_postgres import BA, A

pytestmark = pytest.mark.integration
CHAT_B = "7020001"
PRICE = 400_000
MINUTES = 65
MONEY = (
    "payment_obligations",
    "payment_checkout_attempts",
    "payment_movements",
    "fiscal_receipt_obligations",
)


async def deliveries(h):
    return await query(
        h,
        """SELECT o.id AS outbox, m.id AS message, m.conversation_id,m.provider_chat_id,m.text,
                  o.kind,o.status,o.provider_message_id,o.attempt_id,j.id AS job,j.status AS job_status,
                  j.attempt_count,j.error_code,c.external_connection_id
             FROM app.outbox_events o JOIN app.messages m ON (m.workspace_id,m.id)=(o.workspace_id,o.message_id)
             JOIN platform.messaging_jobs j ON (j.workspace_id,j.outbox_id)=(o.workspace_id,o.id)
             JOIN app.channel_connections c ON (c.workspace_id,c.id)=(m.workspace_id,m.connection_id)
             WHERE o.workspace_id=:w ORDER BY o.id""",
        w=A,
    )


async def accepted_message(h, s, client, outbox_id):
    [row] = [row for row in await deliveries(h) if row["outbox"] == outbox_id]
    assert (row["status"], row["job_status"], row["attempt_count"], row["error_code"]) == (
        "SENT",
        "SUCCEEDED",
        1,
        None,
    )
    [call] = [
        call
        for call, ack in s.wire.accepted
        if str(ack["message_id"]) == row["provider_message_id"]
    ]
    assert (row["conversation_id"], row["provider_chat_id"], row["external_connection_id"]) == (
        client.cid,
        client.chat,
        client.external,
    )
    assert call == {
        "chat_id": client.chat,
        "business_connection_id": client.external,
        "text": row["text"],
    }
    return dict(row)


async def photo_to_quote(h, s, client, event):
    worker, model = client.start()
    message = event["business_message"]
    photo = message["photo"][0]["file_id"]
    offset = len(s.wire.trace)
    await s.send(event)
    jobs = await drain(h, worker)
    [run] = await query(
        h,
        """SELECT r.id AS run,r.job_id,r.media_pin,r.search_pin,r.resume_receipt_id,r.control_generation,
                  e.request_id,e.request_revision,e.source_message_id,e.quote_id,e.phase,
                  u.id AS telegram_receipt,i.id AS inbox,i.status AS inbox_status,
                  m.id AS message,f.id AS file,f.version AS file_version,v.id AS analysis,
                  v.state AS vision_status,v.source_sha256,v.derivative_sha256
             FROM platform.telegram_update_receipts u JOIN platform.inbox_events i ON (i.workspace_id,i.id)=(u.workspace_id,u.inbox_id)
             JOIN app.messages m ON (m.workspace_id,m.id)=(i.workspace_id,i.message_id)
             JOIN app.file_objects f ON (f.workspace_id,f.message_id)=(m.workspace_id,m.id)
             JOIN platform.ai_runs r ON (r.workspace_id,r.conversation_id)=(m.workspace_id,m.conversation_id)
             JOIN platform.vision_analyses v ON (v.workspace_id,v.file_id,v.message_id)=(f.workspace_id,f.id,m.id)
             LEFT JOIN platform.service_request_agent_intents e ON (e.workspace_id,e.run_id)=(r.workspace_id,r.id)
             WHERE (u.workspace_id,u.update_id,m.conversation_id)=(:w,:u,:c)""",
        w=A,
        u=str(event["update_id"]),
        c=client.cid,
    )
    record(
        "photo",
        client=client.resumed["client_id"],
        conversation=client.cid,
        ai_session=worker.ai.settings.session_id,
        update=event["update_id"],
        processing=s.wire.trace[offset:],
        **dict(run),
    )
    assert all(job["status"] == "SUCCEEDED" for job in jobs), jobs
    assert s.wire.trace[offset:] == [("VISION", photo), ("MODEL", "conversation_v9")]
    assert (run["inbox_status"], run["vision_status"]) == ("PROCESSED", "SUCCESS")
    assert str(run["resume_receipt_id"]) == client.resumed["receipt_id"]
    assert str(run["control_generation"]) == client.resumed["accepted_generation"]
    pin = run["media_pin"]
    assert (pin["conversation_id"], pin["client_id"]) == (
        str(client.cid),
        client.resumed["client_id"],
    )
    assert (pin["file_id"], pin["message_id"], pin["analysis_id"], pin["file_version"]) == tuple(
        str(run[key]) for key in ("file", "message", "analysis", "file_version")
    )
    assert run["source_message_id"] == run["message"]
    assert run["source_sha256"] == pin["source_sha256"] == digest(s.wire.photos[photo])
    assert run["derivative_sha256"] == digest(s.wire.derivatives[photo])
    public = await owner_get(
        s.owner, f"/api/v1/workspaces/{A}/businesses/{BA}/portfolio/conversations/{client.cid}"
    )
    assert public["media_pin"] == pin and public["vision_analysis"]["applied"]

    [request] = model.requests
    context = {
        payload["revision"]: payload
        for part in request.request.messages
        if part.role == "context" and (payload := json.loads(part.text)).get("revision")
    }
    [caption] = context["conversation_intake_v1"]["sources"]
    assert (caption["text"], caption["message_id"]) == (message["caption"], pin["message_id"])
    knowledge = context["business_knowledge_v3"]
    [fragment] = knowledge["search"]["fragments"]
    assert (fragment["revision_id"], fragment["text"]) == (s.published["source"], KNOWLEDGE)
    assert knowledge["analysis"]["analysis_id"] == pin["analysis_id"]
    assert run["search_pin"]["release_id"] == s.published["release"]
    client.url = f"{route(client.cid)}/{run['request_id']}"
    detail = await owner_get(s.owner, f"{route(client.cid)}?request_id={run['request_id']}")
    assert (detail["client_id"], detail["conversation_id"], detail["revision"]) == (
        pin["client_id"],
        pin["conversation_id"],
        str(run["request_revision"]),
    )
    link = {key: caption[key] for key in ("message_id", "source_version")}
    assert detail["intent_source"] == link
    assert {fact["field"]: fact["value"] for fact in detail["facts"]} == model.values
    assert all(
        fact["status"] == "client-stated"
        and not fact["conflict"]
        and all(fact["source"][key] == value for key, value in link.items())
        for fact in detail["facts"]
    )

    view = await owner_get(s.owner, client.url + "/quote")
    assert view["status"] == "SENT" and view["quote"], view
    client.quote = quote = view["quote"]
    material = quote["material"]
    assert (
        quote["quote_id"],
        material["request_id"],
        material["client_id"],
        material["conversation_id"],
    ) == (
        str(run["quote_id"]),
        str(run["request_id"]),
        pin["client_id"],
        str(client.cid),
    )
    assert (
        material["amount_minor"],
        material["occupied_minutes"],
        material["deposit"],
        material["release_id"],
    ) == (
        PRICE,
        MINUTES,
        s.bundle["services"][0]["deposit"],
        s.published["release"],
    )
    assert material["price_reference_id"] == material["price_calculation_id"]
    assert material["duration_reference_id"] == material["assessment_id"]
    [basis] = await query(
        h,
        """SELECT p.amount_minor,s.occupied_minutes,p.release_id,p.request_id,p.request_revision
           FROM app.price_calculations p JOIN app.service_assessments s
             ON (p.workspace_id,p.request_id,p.request_revision,p.release_id)=
                (s.workspace_id,s.request_id,s.request_revision,s.release_id)
           WHERE (p.workspace_id,p.id,s.id)=(:w,:p,:s)""",
        w=A,
        p=material["price_calculation_id"],
        s=material["assessment_id"],
    )
    assert (
        basis["amount_minor"],
        basis["occupied_minutes"],
        str(basis["release_id"]),
        basis["request_id"],
        basis["request_revision"],
    ) == (
        PRICE,
        MINUTES,
        s.published["release"],
        run["request_id"],
        run["request_revision"],
    )
    sent = await accepted_message(h, s, client, (await delivery(h, quote))["outbox_id"])
    assert sent["text"] == quote["text"]
    [client.consent] = [
        line for line in sent["text"].splitlines() if line.startswith("Принимаю Q-")
    ]
    assert client.consent == f"Принимаю {quote['code']}"
    record(
        "quote",
        client=pin["client_id"],
        quote=quote["quote_id"],
        code=quote["code"],
        source_version=caption["source_version"],
        chunk=fragment["chunk_id"],
        price=material["price_calculation_id"],
        assessment=material["assessment_id"],
        delivery=sent,
    )


async def agree(h, s, client, event):
    client.worker, model = client.start()
    client.session = client.worker.ai.settings.session_id
    effects = (len(s.embeddings.requests), len(s.wire.accepted))
    await s.send(event)
    jobs = await drain(h, client.worker)
    assert all(job["status"] == "SUCCEEDED" for job in jobs), jobs
    assert not model.requests and effects == (len(s.embeddings.requests), len(s.wire.accepted))
    view = await owner_get(s.owner, client.url + "/quote")
    client.agreement = agreement = view["agreement"]
    assert agreement["quote"] == client.quote
    assert (agreement["status"], agreement["scheduled_at"], agreement["source"]["text"]) == (
        "PLANNED",
        None,
        client.consent,
    )
    [reply] = await query(
        h,
        """SELECT r.kind,r.outcome,r.message_id,r.conversation_id,r.client_id,r.inbox_id
        FROM platform.quote_reply_events r JOIN platform.telegram_update_receipts t
          ON (t.workspace_id,t.inbox_id)=(r.workspace_id,r.inbox_id)
        WHERE (r.workspace_id,r.quote_id,t.update_id)=(:w,:q,:u)""",
        w=A,
        q=client.quote["quote_id"],
        u=str(event["update_id"]),
    )
    assert (
        reply["outcome"],
        reply["conversation_id"],
        str(reply["client_id"]),
        str(reply["message_id"]),
    ) == (
        "ACCEPTED",
        client.cid,
        client.resumed["client_id"],
        agreement["source"]["message_id"],
    )
    client.selection = {
        key: client.quote["material"][key]
        for key in ("workspace_id", "business_id", "client_id", "conversation_id", "request_id")
    } | {
        "quote_id": client.quote["quote_id"],
        **{key: agreement[key] for key in ("order_id", "session_id")},
    }
    record(
        "agreement",
        **client.selection,
        acceptance=agreement["acceptance_id"],
        ai_session=client.session,
        update=event["update_id"],
        source_version=agreement["source"]["source_version"],
        reply=dict(reply),
    )


async def offer(h, s, client, action):
    sent = await accepted_message(h, s, client, action["outbox_id"])
    assert action["selection"] == client.selection and sent["text"] == action["text"]
    offered = action["result"]["offer"]
    by_code = {option["code"]: option for option in offered["options"]}
    codes = re.findall(r"^(S-[A-Z0-9]{6}) ·", sent["text"], re.M)
    assert codes and set(codes) == set(by_code)
    options = [by_code[code] for code in codes]
    for option in options:
        start, end, busy_start, busy_end = [
            datetime.fromisoformat(option[key]).astimezone(ZONE)
            for key in ("visit_start", "visit_end", "busy_start", "busy_end")
        ]
        assert (end - start, start - busy_start, busy_end - end) == (
            timedelta(minutes=MINUTES),
            timedelta(minutes=15),
            timedelta(minutes=5),
        )
        assert (
            f"{option['code']} · {start:%d.%m.%Y %H:%M %z} — {end:%d.%m.%Y %H:%M %z}"
            in sent["text"]
        )
    [row] = await query(
        h,
        """SELECT resource_id,client_id,conversation_id,session_id,local_date,expires_at,
           expires_at > clock_timestamp() AS current
           FROM app.availability_offers WHERE workspace_id=:w AND id=:id""",
        w=A,
        id=offered["offer_id"],
    )
    assert (str(row["client_id"]), str(row["conversation_id"]), str(row["session_id"])) == tuple(
        client.selection[key] for key in ("client_id", "conversation_id", "session_id")
    )
    assert row["current"] and offered["timezone"] == ZONE.key
    assert str(row["local_date"]) == offered["date"]
    record(
        "offer",
        outcome=action["result"]["outcome"],
        run=action["run_id"],
        source=action["source_message_id"],
        offer=offered["offer_id"],
        delivery=sent,
        **dict(row),
        options=options,
    )
    return SimpleNamespace(**dict(row), options=options, id=offered["offer_id"], sent=sent)


async def visits(h):
    return [
        dict(row)
        for row in await query(
            h,
            """
        SELECT v.id AS appointment_id,v.hold_id,v.allocation_id,v.session_id,v.resource_id,v.status,
               v.visit_start,v.visit_end,lower(a.occupied) AS busy_start,upper(a.occupied) AS busy_end,
               a.kind AS allocation_kind,a.released_at,h.option_id,h.expires_at,v.confirmed_at
        FROM app.appointments v JOIN app.reservation_holds h ON (h.workspace_id,h.id)=(v.workspace_id,v.hold_id)
        JOIN app.resource_allocations a ON (a.workspace_id,a.id)=(v.workspace_id,v.allocation_id)
        WHERE v.workspace_id=:w ORDER BY v.visit_start""",
            w=A,
        )
    ]


async def assert_occupancy(h, s, n):
    totals = await counts(h)
    [occupancy] = await query(
        h,
        """SELECT count(*) AS allocations,
        count(*) FILTER(WHERE released_at IS NULL AND kind='APPOINTMENT') AS active
        FROM app.resource_allocations WHERE workspace_id=:w""",
        w=A,
    )
    assert (
        totals["reservation_holds"],
        totals["appointments"],
        occupancy["allocations"],
        occupancy["active"],
    ) == (n, n, n, n)
    assert all(totals[key] == 0 for key in MONEY) and not s.shop.requests
    rows = await visits(h)
    assert len(rows) == n
    assert all(
        row["allocation_kind"] == "APPOINTMENT"
        and row["released_at"] is None
        and row["confirmed_at"] < row["expires_at"]
        and row["status"] == "CONFIRMED"
        for row in rows
    )
    record(
        "occupancy",
        totals=totals,
        **dict(occupancy),
        accepted=len(s.wire.accepted),
        shop=0,
        visits=rows,
    )
    return rows


async def confirmation(h, s, client, action, visit, option):
    result = action["result"]
    assert (result["outcome"], action["selection"], str(action["option_id"])) == (
        "CONFIRMED",
        client.selection,
        option["option_id"],
    )
    for key in ("appointment_id", "hold_id", "allocation_id", "session_id"):
        assert str(visit[key]) == result[key]
    for key in ("visit_start", "visit_end", "busy_start", "busy_end"):
        assert visit[key] == datetime.fromisoformat(option[key])
    sent = await accepted_message(h, s, client, action["outbox_id"])
    assert sent["text"] == action["text"] and "Визит подтверждён." in sent["text"]
    record(
        "confirmation",
        run=action["run_id"],
        source=action["source_message_id"],
        option=action["option_id"],
        appointment=visit["appointment_id"],
        delivery=sent,
    )
    return sent


def follow(client, update, message, value, **kwargs):
    return inbound(update, message, value, chat=client.chat, external=client.external, **kwargs)


async def replay_choices(h, s, originals, events, jobs):
    before = await counts(h), await visits(h), await deliveries(h)
    calls = (
        list(s.wire.calls),
        list(s.wire.accepted),
        list(s.wire.trace),
        len(s.embeddings.requests),
    )
    async with AsyncExitStack() as stack:
        restarted = [
            start_worker(h, s, worker, stack, f"d1-restart-{i}")
            for i, worker in enumerate(originals.values())
        ]
        for event in events:
            await s.send(event)
        for worker, model in restarted:
            assert await drain(h, worker, before_reminder=True) == jobs
            assert not model.requests
    assert before == (await counts(h), await visits(h), await deliveries(h))
    assert calls == (s.wire.calls, s.wire.accepted, s.wire.trace, len(s.embeddings.requests))
    assert all(job["status"] != "DEAD" for job in jobs)
    record(
        "replayed",
        updates=[event["update_id"] for event in events],
        restarted=[worker.worker_id for worker, _ in restarted],
        accepted=len(s.wire.accepted),
        job_statuses={
            status: sum(job["status"] == status for job in jobs)
            for status in ("SUCCEEDED", "READY", "DEAD")
        },
        delivery=before[2],
    )


@pytest.mark.asyncio
async def test_m11_2a_d1(scheduling_pg, auth, monkeypatch):
    h = scheduling_pg
    wire = Wire()
    monkeypatch.setattr(m11_1b_fixtures, "Wire", lambda: wire)
    monkeypatch.setattr(m11_a1, "A1Model", lambda route: Model(route, wire.trace))
    async with journey(h, auth, monkeypatch, terms("NONE", fixed_price(PRICE)), paid=False) as s:
        a = SimpleNamespace(cid=s.cid, chat=CLIENT, external=EXTERNAL, resumed=s.resumed)
        a.start = await s.start()
        a_worker, _ = a.start()
        record(
            "admission",
            client=a.resumed["client_id"],
            conversation=a.cid,
            session=a_worker.ai.settings.session_id,
        )
        b_connection = await provision_second_route(h)
        b = SimpleNamespace(chat=CHAT_B, external=SECOND_EXTERNAL)
        await s.send(follow(b, 100002, 601, "Здравствуйте, хочу записаться к мастеру."))
        assert all(job["status"] == "SUCCEEDED" for job in await drain(h, s.delivery_worker()))
        [other] = await query(
            h,
            """SELECT id,client_id FROM app.conversations
              WHERE (workspace_id,business_id,connection_id,provider_chat_id)=(:w,:b,:c,:chat)""",
            w=A,
            b=BA,
            c=b_connection,
            chat=b.chat,
        )
        b.cid = other["id"]
        b.resumed = await resume(s.owner, s.token, b.cid)
        assert str(other["client_id"]) == b.resumed["client_id"] != a.resumed["client_id"]
        b.start = await runtime(
            h,
            b.cid,
            a_worker.telegram,
            s.embeddings,
            a_worker.files,
            None,
            False,
            a_worker.ai.database.turn_vision.client,
            s.stack,
            None,
        )
        await photo_to_quote(h, s, a, follow(a, 100003, 502, TEXT, photo=PHOTO))
        # A distinct image and caption make any cross-client source substitution visible.
        caption_b = "Мой эскиз другой. " + TEXT.replace("flower", "fern")
        original_b = b.start

        def fern_model():
            worker, model = original_b()
            model.values = FLOWER | {"idea": "fern"}
            return worker, model

        b.start = fern_model
        await photo_to_quote(h, s, b, follow(b, 100004, 602, caption_b, photo=SECOND_PHOTO))
        assert a.quote["quote_id"] != b.quote["quote_id"] and a.consent != b.consent
        assert len(wire.accepted) == 2
        before_consent = await counts(h)
        assert all(
            before_consent[key] == 0
            for key in (
                "quote_acceptances",
                "service_orders",
                "service_sessions",
                "reservation_holds",
                "appointments",
            )
        )
        record("before_consent", counts=before_consent, accepted=len(wire.accepted))
        # Telegram source time has second precision. The consent follows both delivered Quotes.
        await asyncio.sleep(1.01)
        a.start = await s.start()
        b.start = await runtime(
            h,
            b.cid,
            a_worker.telegram,
            s.embeddings,
            a_worker.files,
            None,
            False,
            a_worker.ai.database.turn_vision.client,
            s.stack,
            None,
        )
        await agree(h, s, a, follow(a, 100005, 503, a.consent))
        await agree(h, s, b, follow(b, 100006, 603, b.consent))
        assert a.session != b.session
        totals = await counts(h)
        assert all(
            totals[key] == 2
            for key in (
                "clients",
                "conversations",
                "service_requests",
                "service_assessments",
                "price_calculations",
                "quotes",
                "quote_acceptances",
                "service_orders",
                "service_sessions",
            )
        )

        for client, event in (
            (a, follow(a, 100007, 504, LIST_REQUEST)),
            (b, follow(b, 100008, 604, LIST_REQUEST)),
        ):
            await s.send(event)
            jobs = await drain(h, client.worker)
            action = await scheduling_action(h, client.cid, LIST_REQUEST, jobs[-5:])
            assert action["intent"] == "list_availability"
            client.offer = await offer(h, s, client, action)
            [client.option] = [
                option
                for option in client.offer.options
                if datetime.fromisoformat(option["visit_start"]).astimezone(ZONE).strftime("%H:%M")
                == "16:00"
            ]
            tomorrow = datetime.fromtimestamp(
                event["business_message"]["date"], ZONE
            ).date() + timedelta(days=1)
            assert client.offer.local_date == tomorrow
        assert a.offer.resource_id == b.offer.resource_id and a.offer.id != b.offer.id
        assert (
            a.option["option_id"] != b.option["option_id"] and a.option["code"] != b.option["code"]
        )
        interval = ("visit_start", "visit_end", "busy_start", "busy_end")
        assert all(a.option[key] == b.option[key] for key in interval)
        assert len(s.wire.accepted) == 4
        await assert_occupancy(h, s, 0)
        assert not (await owner_get(s.owner, day_route(a.offer.local_date)))["entries"]

        rows = await query(
            h,
            """SELECT c.id,d.provider_chat_id,c.status,t.can_reply,t.is_enabled,
                t.observed_generation=t.generation AS current
            FROM app.channel_connections c JOIN platform.telegram_connection_state t
            ON (t.workspace_id,t.connection_id)=(c.workspace_id,c.id)
            JOIN app.scheduling_resources r ON (r.workspace_id,r.business_id)=(c.workspace_id,c.business_id)
            LEFT JOIN app.conversations d ON (d.workspace_id,d.connection_id)=(c.workspace_id,c.id)
            WHERE c.workspace_id=:w AND d.id IN (:a,:b) AND r.id=:resource""",
            w=A,
            a=a.cid,
            b=b.cid,
            resource=a.offer.resource_id,
        )
        assert len(rows) == 2 and all(
            r["status"] == "ACTIVE" and r["can_reply"] and r["is_enabled"] and r["current"]
            for r in rows
        )
        ids = {r["provider_chat_id"]: r["id"] for r in rows}
        originals = {ids[a.chat]: a.worker, ids[b.chat]: b.worker}
        for client in (a, b):
            control = await owner_get(
                s.owner, f"/api/v1/workspaces/{A}/conversations/{client.cid}/control"
            )
            assert control["control_mode"] == "AI"
        choice_a = follow(a, 100009, 505, f"Выбираю {a.option['code']}")
        choice_b = follow(b, 100010, 605, f"Выбираю {b.option['code']}")
        await asyncio.gather(s.send(choice_a), s.send(choice_b))
        ready = await ready_choices(h, h.kernel, originals)
        overlap = await compete(h, s, originals, ready)
        assert overlap["observed_at"] < min(a.offer.expires_at, b.offer.expires_at)
        # SEND_AI_TEXT uses the configured AI worker's Telegram transport.
        jobs = await drain(h, a.worker, before_reminder=True)
        pick_a = await scheduling_action(h, a.cid, choice_a["business_message"]["text"], jobs[-8:])
        pick_b = await scheduling_action(h, b.cid, choice_b["business_message"]["text"], jobs[-8:])
        [first] = await assert_occupancy(h, s, 1)
        a_sent = await confirmation(h, s, a, pick_a, first, a.option)
        assert (pick_b["result"]["outcome"], str(pick_b["option_id"])) == (
            "OPTION_UNAVAILABLE",
            b.option["option_id"],
        )
        alternative = await offer(h, s, b, pick_b)
        assert (
            alternative.id not in {a.offer.id, b.offer.id}
            and alternative.resource_id == a.offer.resource_id
        )
        assert alternative.local_date == b.offer.local_date
        assert alternative.sent["text"].startswith("Это время уже занято")
        assert "«fern»" in alternative.sent["text"] and "«flower»" not in alternative.sent["text"]
        assert all(
            key not in alternative.sent["text"]
            for key in (
                str(a.cid),
                a.resumed["client_id"],
                a.quote["quote_id"],
                a.quote["code"],
                a.option["code"],
            )
        )
        assert all(
            datetime.fromisoformat(item["busy_start"]) >= first["busy_end"]
            for item in alternative.options
        )
        assert len(wire.accepted) == 6 and all(
            item[0]["chat_id"] != b.chat or "Визит подтверждён." not in item[0]["text"]
            for item in wire.accepted
        )
        [active] = (await owner_get(s.owner, day_route(a.offer.local_date)))["entries"]
        assert active["selection"]["client_id"] == a.resumed["client_id"]
        assert active["booking"]["appointment_id"] == str(first["appointment_id"])

        [spent] = await query(
            h,
            """SELECT id,max_calls,max_cost,expires_at,revoked_at,
               platform.portfolio_session_usage(workspace_id,business_id,id) AS usage
               FROM platform.portfolio_ai_sessions WHERE (workspace_id,id)=(:w,:s)""",
            w=A,
            s=b.session,
        )
        record("alternative_admission", exhausted=dict(spent))
        assert spent["usage"]["calls"] == spent["max_calls"] == 4 and spent["revoked_at"] is None
        # The list and the first choice each reserve an embedding plus a model call.
        # Grant a separate bounded TEST admission for B's third calendar turn.
        b.start = await runtime(
            h,
            b.cid,
            a_worker.telegram,
            s.embeddings,
            a_worker.files,
            None,
            False,
            a_worker.ai.database.turn_vision.client,
            s.stack,
            None,
        )
        b.worker, _ = b.start()
        assert b.worker.ai.settings.session_id != b.session
        assert b.worker.ai.settings.conversation_id == b.cid
        record(
            "alternative_scope",
            client=b.resumed["client_id"],
            conversation=b.cid,
            prior=b.session,
            current=b.worker.ai.settings.session_id,
        )
        originals[ids[b.chat]] = b.worker
        b.option = alternative.options[0]
        replacement = follow(b, 100011, 606, f"Выбираю {b.option['code']}")
        await s.send(replacement)
        jobs = await drain(h, b.worker, before_reminder=True)
        pick_new = await scheduling_action(
            h, b.cid, replacement["business_message"]["text"], jobs[-5:]
        )
        same, second = await assert_occupancy(h, s, 2)
        assert same == first and first["busy_end"] <= second["busy_start"]
        b_sent = await confirmation(h, s, b, pick_new, second, b.option)
        assert len(wire.accepted) == 7
        assert [
            body["chat_id"] for body, _ in wire.accepted if "Визит подтверждён." in body["text"]
        ] == [a.chat, b.chat]
        await replay_choices(h, s, originals, (choice_a, choice_b, replacement), jobs)

        calendar = await owner_get(s.owner, day_route(a.offer.local_date))
        assert calendar["timezone"] == ZONE.key and calendar["resource_id"] == str(
            a.offer.resource_id
        )
        assert len(calendar["entries"]) == 2
        visible = []
        for client, visit, sent, entry in zip(
            (a, b), (first, second), (a_sent, b_sent), calendar["entries"], strict=True
        ):
            assert entry["kind"] == "APPOINTMENT"
            selection = {
                key: value
                for key, value in client.selection.items()
                if key not in ("workspace_id", "business_id")
            }
            assert entry["selection"] == selection
            booking = await owner_get(s.owner, Work(client.url, client.agreement).booking_url())
            assert entry["booking"] == booking["booking"]
            assert entry["booking"]["appointment_id"] == str(visit["appointment_id"])
            assert entry["booking"]["outcome"] == "CONFIRMED"
            record("owner", selection=selection, booking=entry["booking"])
            visible.append(
                selection
                | {
                    "appointment": visit["appointment_id"],
                    "confirmation": sent["message"],
                    "confirmation_text": sent["text"],
                    "quote_code": client.quote["code"],
                }
                | {key: visit[key].astimezone(ZONE).strftime("%H:%M") for key in interval}
            )
        reports = await browser(
            s.app,
            auth,
            {
                "workspace": A,
                "business": BA,
                "timezone": ZONE.key,
                "day": a.offer.local_date,
                "works": visible,
            },
        )
        assert {(row["width"], row["height"], row["phase"]) for row in reports} == {
            (width, height, phase)
            for width, height in ((1280, 720), (393, 727))
            for phase in ("initial", "reload")
        }
        assert all(
            [work["appointment"] for work in row["works"]]
            == [str(first["appointment_id"]), str(second["appointment_id"])]
            for row in reports
        )
