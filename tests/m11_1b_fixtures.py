"""Synthetic transports and read-side evidence for the M11.1B journeys."""

import asyncio
import hashlib
import json
import os
import re
import socket
from contextlib import AsyncExitStack, aclosing, asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlsplit
from uuid import UUID

import httpx
import uvicorn
from asm.ai.vision import VisionClient
from asm.client_payments.reconciliation import PaymentReconciliation
from asm.files.provider import ChannelImageProvider
from asm.files.transfer import FetchTransfer
from asm.foundation import create_app
from asm.messaging.worker import Worker
from m5_knowledge_search_fixtures import ControlledEmbeddings, owner_unit, publication
from m7_scheduling_fixtures import POLICY
from m8_fiscal_fixtures import seed_fiscal_profile
from m8_payment_checkout_fixtures import SHOP, checkout_worker
from m11_a1 import (
    KNOWLEDGE,
    LIST_REQUEST,
    PHOTO,
    TEXT,
    ZONE,
    Wire,
    resume,
    runtime,
    verify_analysis,
)
from m11_a1_fixtures import (
    counts,
    drain,
    reminder_clock,
    reply,
    scheduling_action,
    verify_agreement,
)
from starlette.staticfiles import StaticFiles
from test_auth_postgres import LOGIN
from test_m2_1_postgres import query
from test_m3_1_native_context_postgres import scalar
from test_m3_1_provenance_postgres import raw
from test_m4_reply_rights_postgres import telegram
from test_m6_agent_intents_postgres import FLOWER
from test_m6_owner_decisions_postgres import owner_get
from test_m6_pricing_postgres import sign_in
from test_m6_service_requests_api_postgres import route
from test_m8_payment_reconciliation_postgres import ReconciliationWire, inbox, notify
from test_m9_appointment_reminder_postgres import enable_policy, reminder
from test_tenancy_postgres import BA, A


def record(stage, **fields):
    print(
        "M11.1B",
        json.dumps({"stage": stage, **fields}, default=str, ensure_ascii=False),
        flush=True,
    )


async def setup(h, embeddings, bundle, *, paid):
    receipt, state, _ = await publication(h, [KNOWLEDGE], embeddings, bundle=bundle)
    async with owner_unit(h) as owner:
        schedule = await owner.scheduling_owner_read(BA, "consultation", None)
        await owner.scheduling_owner_command(
            BA,
            "consultation",
            "schedule",
            {
                "expected_version": schedule["schedule_version"],
                "timezone": ZONE.key,
                "week": [
                    {"weekday": day, "start_minute": 945, "end_minute": 1200} for day in range(7)
                ],
            },
        )
        schedule = await owner.scheduling_owner_read(BA, "consultation", None)
        await owner.scheduling_owner_command(
            BA,
            "consultation",
            "policy",
            {key: value for key, value in POLICY.items() if key != "action"}
            | {"expected_version": schedule["schedule_version"], "buffer_before_minutes": 15},
        )
        schedule = await owner.scheduling_owner_read(BA, "consultation", None)
    await enable_policy(h, late=30)
    fiscal = await seed_fiscal_profile(h) if paid else None
    published = {
        "activation": state["activation_version"],
        "source": state["sources"][0]["head"]["revision_id"],
        "build": state["builds"][0]["build_id"],
        "release": receipt["result"]["release_id"],
    }
    service = bundle["services"][0]
    record(
        "setup",
        business=BA,
        schedule=schedule["schedule_version"],
        fiscal=fiscal,
        policies={key: service[key] for key in ("price", "duration", "deposit")},
        **published,
    )
    return published


@asynccontextmanager
async def journey(h, auth, monkeypatch, bundle, *, paid):
    assert await scalar(h, "SELECT version_num FROM platform.alembic_version") == "0061"
    assert await scalar(h, "SELECT current_setting('server_version_num')") == "180006"
    embeddings = ControlledEmbeddings()
    wire = Wire()
    shop = ReconciliationWire()
    tg = telegram(wire.request)
    monkeypatch.setenv("ASM_TELEGRAM_ENABLED", "true")
    monkeypatch.setenv("ASM_TELEGRAM_EXPECTED_BOT_ID", tg.settings.bot_id)
    monkeypatch.setenv("ASM_TELEGRAM_WEBHOOK_URL", tg.settings.webhook_url)
    monkeypatch.setenv("TG_BOT_TOKEN", tg.settings.token.get_secret_value())
    monkeypatch.setenv("TG_WEBHOOK_SECRET", tg.settings.webhook_secret.get_secret_value())
    async with AsyncExitStack() as stack:
        await stack.enter_async_context(aclosing(tg))
        vision = VisionClient(httpx.MockTransport(wire.vision))
        app = create_app(
            auth.settings,
            telegram=tg,
            object_storage=h.store,
            portfolio_storage=h.store,
            portfolio_vision=vision,
            portfolio_embeddings=embeddings.client,
            knowledge_embeddings=embeddings.client,
        )
        await stack.enter_async_context(app.router.lifespan_context(app))
        client = await stack.enter_async_context(
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url=auth.settings.auth_origins[0]
            )
        )
        owner = SimpleNamespace(client=client, password=auth.password)
        token = await sign_in(owner)
        published = await setup(h, embeddings, bundle, paid=paid)
        checkout = reconciliation = None
        if paid:
            payment, adapter = await checkout_worker(h, shop, telegram_client=tg)
            await stack.enter_async_context(aclosing(adapter))
            checkout = payment.checkout
            reconciliation = PaymentReconciliation(h.kernel, adapter, {SHOP.scope: SHOP})
        files = FetchTransfer(h.files, h.kernel, ChannelImageProvider(h.provider, tg), h.store)
        stack.push_async_callback(files.close)

        async def send(event):
            response = await client.post(
                "/webhooks/telegram",
                json=event,
                headers={
                    "X-Telegram-Bot-Api-Secret-Token": tg.settings.webhook_secret.get_secret_value()
                },
            )
            assert response.status_code == 200 and response.json() == {"ok": True}

        initial = await counts(h)
        record("before", counts=initial, shop_get=len(shop.requests))
        assert not any(initial.values())
        await send(raw(value="Здравствуйте!"))
        bare = Worker(h.kernel, h.adapter, telegram=tg, files=files)
        assert all(job["status"] == "SUCCEEDED" for job in await drain(h, bare))
        cid = await scalar(h, "SELECT id FROM app.conversations WHERE workspace_id=:w", w=A)
        resumed = await resume(owner, token, cid)

        async def start():
            return await runtime(
                h, cid, tg, embeddings, files, checkout, False, vision, stack, reconciliation
            )

        def delivery_worker():
            return Worker(
                h.kernel,
                h.adapter,
                telegram=tg,
                checkout=checkout,
                reconciliation=reconciliation,
                fiscal_receipts=True,
            )

        yield SimpleNamespace(
            app=app,
            owner=owner,
            token=token,
            wire=wire,
            shop=shop,
            send=send,
            cid=cid,
            resumed=resumed,
            start=start,
            delivery_worker=delivery_worker,
            published=published,
            bundle=bundle,
            embeddings=embeddings,
            reconciliation=reconciliation,
            stack=stack,
        )


async def drain_owner_wait(h, worker):
    """Drain current work while a scheduled owner timer is still in the future."""
    async with asyncio.timeout(20):
        while True:
            worked = await worker.run_once()
            if worker.ai is not None:
                worked = await worker.run_once(ai_only=True) or worked
            if worked:
                continue
            jobs = await query(
                h,
                """SELECT id,kind,step,status,error_code,turn_outcome,
                          available_at > clock_timestamp() AS future
                   FROM platform.messaging_jobs WHERE workspace_id=:w ORDER BY created_at""",
                w=A,
            )
            if jobs and all(
                job["status"] in {"SUCCEEDED", "DEAD"}
                or (
                    job["kind"] == "OWNER_DECISION_TIMER"
                    and job["status"] == "READY"
                    and job["future"]
                )
                for job in jobs
            ):
                return jobs
            await asyncio.sleep(0.1)


async def photo_request(h, session, *, owner_wait=False):
    start = await session.start()
    worker, model = start()
    event = raw(100002, 502, photo=PHOTO, value=TEXT)
    event["business_message"]["photo"][0].update(width=64, height=96)
    await session.send(event)
    jobs = await (drain_owner_wait if owner_wait else drain)(h, worker)
    [run] = await query(
        h,
        """SELECT id,job_id,turn_id,search_pin,media_pin,resume_receipt_id,control_generation,
                  result->>'kind' AS result FROM platform.ai_runs
           WHERE (workspace_id,conversation_id)=(:w,:c)""",
        w=A,
        c=session.cid,
    )
    pin = run["media_pin"]
    totals = await counts(h)
    record(
        "photo",
        run=run["id"],
        turn=run["turn_id"],
        pin=pin,
        counts=totals,
        vision=session.wire.vision_calls,
        model=len(model.requests),
    )
    [generation] = [job for job in jobs if job["step"] == "AI_GENERATE"]
    assert run["job_id"] == generation["id"]
    assert all(
        job["status"] == "SUCCEEDED"
        or (
            owner_wait
            and job["kind"] == "OWNER_DECISION_TIMER"
            and job["status"] == "READY"
            and job["future"]
        )
        for job in jobs
    ), jobs
    assert str(run["resume_receipt_id"]) == session.resumed["receipt_id"]
    assert str(run["control_generation"]) == session.resumed["accepted_generation"]
    assert (
        pin["conversation_id"] == str(session.cid)
        and pin["client_id"] == session.resumed["client_id"]
    )
    assert pin["source_sha256"] == hashlib.sha256(session.wire.photo).hexdigest()
    media = await owner_get(
        session.owner,
        f"/api/v1/workspaces/{A}/businesses/{BA}/portfolio/conversations/{session.cid}",
    )
    assert media["media_pin"] == pin
    await verify_analysis(h, session.wire, media, pin)

    [request] = model.requests
    context = {
        value["revision"]: value
        for message in request.request.messages
        if message.role == "context"
        if (value := json.loads(message.text)).get("revision")
    }
    [caption] = context["conversation_intake_v1"]["sources"]
    assert (caption["text"], caption["message_id"]) == (TEXT, pin["message_id"])
    knowledge = context["business_knowledge_v3"]
    analysis = knowledge["analysis"]
    assert (
        analysis["status"],
        analysis["analysis_id"],
        analysis["source_sha256"],
        analysis["derivative_sha256"],
    ) == (
        "ANALYSED",
        pin["analysis_id"],
        pin["source_sha256"],
        session.wire.derivative,
    )
    [fragment] = knowledge["search"]["fragments"]
    assert (fragment["revision_id"], fragment["text"], fragment["authority"]) == (
        session.published["source"],
        KNOWLEDGE,
        "OWNER_CONFIRMED_EXPLANATION",
    )
    assert (run["search_pin"]["release_id"], run["search_pin"]["build_id"]) == (
        session.published["release"],
        session.published["build"],
    )
    config = knowledge["configuration"]
    assert config["status"] == "PUBLISHED" and config["structured_rules_authoritative"]
    assert config["activation_version"] == session.published["activation"]
    service = next(item for item in config["services"] if item["id"] == "consultation")
    for key in ("price", "duration", "deposit"):
        assert service[key] == session.bundle["services"][0][key]

    assert run["result"] == "no_reply" and model.answer.reason == "REQUEST_PREPARATION"
    [intent] = model.answer.intents
    assert intent.name == "prepare_service_request"
    assert intent.source.model_dump(mode="json") == {
        key: caption[key] for key in ("message_id", "source_version")
    }
    [effect] = await query(
        h,
        """SELECT request_id,request_revision,source_message_id,quote_id,approval_id,phase
           FROM platform.service_request_agent_intents WHERE (workspace_id,run_id)=(:w,:r)""",
        w=A,
        r=run["id"],
    )
    assert str(effect["source_message_id"]) == pin["message_id"]
    cid = session.cid
    request_id = str(effect["request_id"])
    detail = await owner_get(session.owner, f"{route(cid)}?request_id={request_id}")
    assert (
        detail["client_id"],
        detail["conversation_id"],
        detail["request_id"],
        detail["revision"],
    ) == (
        pin["client_id"],
        str(cid),
        request_id,
        str(effect["request_revision"]),
    )
    assert detail["intent_source"] == intent.source.model_dump(mode="json")
    assert {fact["field"]: fact["value"] for fact in detail["facts"]} == FLOWER
    for fact in detail["facts"]:
        assert fact["status"] == "client-stated" and not fact["conflict"]
        assert all(fact["source"][key] == caption[key] for key in ("message_id", "source_version"))
    record(
        "request",
        client=pin["client_id"],
        conversation=cid,
        run=run["id"],
        chunk=fragment["chunk_id"],
        source_version=caption["source_version"],
        **dict(effect),
    )
    return SimpleNamespace(
        url=f"{route(cid)}/{request_id}",
        detail=detail,
        effect=effect,
        event=event,
        worker=worker,
        start=start,
        model=model,
        totals=totals,
    )


async def choose_time(h, session, request, quote, minutes):
    # Restart under the original admission for a repeat of the source photo.
    worker, model = request.start()
    before_photo = await drain(h, worker)
    before_counts = await counts(h)
    transport = list(session.wire.calls)
    await session.send(request.event)
    assert await drain(h, worker) == before_photo
    assert await counts(h) == before_counts and not model.requests
    assert session.wire.calls == transport

    [phrase] = [
        line
        for line in session.wire.sent[-1]["text"].splitlines()
        if line.startswith("Принимаю Q-")
    ]
    assert phrase == f"Принимаю {quote['code']}"
    quote_url = request.url + "/quote"
    start = await session.start()
    worker, model = start()
    embedding_calls = len(session.embeddings.requests)
    # Quote delivery and consent are ordered at Telegram's second precision.
    await asyncio.sleep(1.01)
    consent = reply(100003, 503, phrase)
    await session.send(consent)
    jobs = await drain(h, worker)
    agreement = await verify_agreement(h, session.owner, quote_url, quote, phrase)
    await session.send(consent)
    worker, replay_model = start()
    assert await drain(h, worker) == jobs
    await session.send(reply(100004, 504, phrase))
    jobs = await drain(h, worker)
    assert await verify_agreement(h, session.owner, quote_url, quote, phrase) == agreement
    spent = await query(
        h,
        """SELECT id,max_calls,platform.portfolio_session_usage(workspace_id,business_id,id) AS usage
           FROM platform.portfolio_ai_sessions WHERE (workspace_id,conversation_id)=(:w,:c)
           ORDER BY id""",
        w=A,
        c=session.cid,
    )
    counts_at_consent = (
        len(model.requests) + len(replay_model.requests),
        len(session.embeddings.requests) - embedding_calls,
        sum(job["status"] == "DEAD" for job in jobs),
    )
    record("consent", ai_sessions=list(map(dict, spent)), delta=counts_at_consent)
    assert counts_at_consent == (0, 0, 0) and session.wire.calls == transport
    assert len(spent) == 2 and spent[-1]["usage"]["calls"] == 0 < spent[-1]["max_calls"]

    worker, calendar = start()
    await session.send(reply(100005, 505, LIST_REQUEST))
    listing_jobs = await drain(h, worker)
    listing = await scheduling_action(h, session.cid, LIST_REQUEST, listing_jobs[len(jobs) :])
    assert (listing["intent"], listing["delivery_status"]) == ("list_availability", "SENT")
    delivered = session.wire.sent[-1]["text"]
    assert delivered == listing["text"]
    codes = re.findall(r"S-[A-Z0-9]{6}", delivered)
    options = {item["code"]: item for item in listing["result"]["offer"]["options"]}
    assert codes and set(codes) == set(options)
    code = codes[0]
    option = options[code]
    assert datetime.fromisoformat(option["visit_end"]) - datetime.fromisoformat(
        option["visit_start"]
    ) == timedelta(minutes=minutes)
    text = f"Выбираю {code}"
    chosen = reply(100006, 506, text)
    await session.send(chosen)
    choice_jobs = await drain(h, worker, before_reminder=True)
    choice = await scheduling_action(h, session.cid, text, choice_jobs[len(listing_jobs) :])
    assert str(choice["option_id"]) == option["option_id"]
    material = quote["material"]
    assert choice["selection"] == {
        key: material[key]
        for key in ("workspace_id", "business_id", "client_id", "conversation_id", "request_id")
    } | {
        "quote_id": quote["quote_id"],
        "order_id": agreement["order_id"],
        "session_id": agreement["session_id"],
    }
    assert len(calendar.requests) == 2
    effects = await counts(h)
    transport = list(session.wire.calls)
    shop_requests = list(session.shop.requests)
    await session.send(chosen)
    worker, model = start()
    assert await drain(h, worker, before_reminder=True) == choice_jobs
    assert not model.requests and session.wire.calls == transport
    assert await counts(h) == effects and session.shop.requests == shop_requests
    record(
        "selection",
        option=option["option_id"],
        start=option["visit_start"],
        end=option["visit_end"],
        list_run=listing["run_id"],
        select_run=choice["run_id"],
        outcome=choice["result"]["outcome"],
        counts=effects,
    )
    return SimpleNamespace(
        agreement=agreement,
        start=start,
        worker=worker,
        jobs=choice_jobs,
        choice=choice,
        option=option,
        event=chosen,
    )


async def paid_visit(h, auth, session, booked, *, amount_minor):
    result = booked.choice["result"]
    assert result["outcome"] == "HELD"
    hold = UUID(result["hold_id"])
    [checkout] = await query(
        h,
        """SELECT a.id AS attempt_id,a.provider_id,a.status,a.provider_status,a.outbox_id,
                  a.conversation_id,a.client_id,b.status AS delivery,j.status AS job_status,
                  p.id AS obligation_id,p.acceptance_id,p.quote_id,p.price_minor,p.amount_minor,
                  p.currency,p.mode,p.percent,p.rounding_version,p.deposit_terms_version,
                  p.order_id,p.session_id,r.id AS hold_id,r.option_id,r.allocation_id,r.expires_at
           FROM app.reservation_holds r JOIN app.payment_obligations p
             ON (r.workspace_id,r.session_id)=(p.workspace_id,p.session_id)
           LEFT JOIN app.payment_checkout_attempts a
             ON (a.workspace_id,a.obligation_id,a.hold_id)=(p.workspace_id,p.id,r.id)
           LEFT JOIN app.outbox_events b ON (b.workspace_id,b.id)=(a.workspace_id,a.outbox_id)
           LEFT JOIN platform.messaging_jobs j ON (j.workspace_id,j.id)=(a.workspace_id,a.send_job_id)
           WHERE (r.workspace_id,r.id)=(:w,:hold)""",
        w=A,
        hold=hold,
    )
    before = await counts(h)
    record(
        "checkout",
        **dict(checkout),
        counts=before,
        shop_methods=[m for m, *_ in session.shop.requests],
    )
    quote = booked.agreement["quote"]
    material = quote["material"]
    terms = material["deposit"]
    for key in ("order_id", "session_id", "acceptance_id"):
        assert str(checkout[key]) == booked.agreement[key]
    assert str(checkout["quote_id"]) == quote["quote_id"]
    assert str(checkout["deposit_terms_version"]) == material["deposit_terms_version"]
    assert (checkout["price_minor"], checkout["amount_minor"], checkout["currency"]) == (
        material["amount_minor"],
        amount_minor,
        "RUB",
    )
    assert (checkout["mode"], checkout["percent"], checkout["rounding_version"]) == (
        terms["mode"],
        terms["percent"],
        "HALF_UP_V1" if terms["mode"] == "PERCENT_DEPOSIT" else None,
    )
    for key in ("client_id", "conversation_id"):
        assert str(checkout[key]) == material[key]
    assert str(checkout["allocation_id"]) == result["allocation_id"]
    assert str(checkout["option_id"]) == booked.option["option_id"]
    assert checkout["expires_at"] == datetime.fromisoformat(result["expires_at"])
    assert (
        checkout["status"],
        checkout["provider_status"],
        checkout["delivery"],
        checkout["job_status"],
    ) == (
        "READY",
        "pending",
        "SENT",
        "SUCCEEDED",
    )
    assert all(
        before[key] == 1
        for key in ("reservation_holds", "payment_obligations", "payment_checkout_attempts")
    )
    assert all(
        before[key] == 0
        for key in ("payment_movements", "appointments", "fiscal_receipt_obligations")
    )

    shop = session.shop
    wire = session.wire
    [provider] = shop.objects.values()
    assert provider["id"] == checkout["provider_id"]
    assert provider["amount"] == {
        "value": f"{amount_minor // 100}.{amount_minor % 100:02d}",
        "currency": "RUB",
    }
    url = shop.payment_view(provider)["confirmation"]["confirmation_url"]
    assert sum(url in message["text"] for message in wire.sent) == 1
    assert not any(message["text"].startswith("Запись подтверждена") for message in wire.sent)
    assert [(method, path) for method, path, *_ in shop.requests] == [
        ("GET", "/v3/payments"),
        ("POST", "/v3/payments"),
    ]
    client = await session.stack.enter_async_context(
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=session.app, client=("185.71.76.8", 32123)),
            base_url=auth.settings.auth_origins[0],
        )
    )
    payment = shop.paid()
    assert datetime.fromisoformat(payment["captured_at"]) < checkout["expires_at"]
    assert await notify(client, provider["id"]) == 200
    pending = await inbox(h, provider["id"])
    assert (pending["status"], pending["attempts"]) == ("READY", 0)
    assert await counts(h) == before and not shop.verified_gets
    assert await session.reconciliation.run_once()
    assert shop.verified_gets == [("payments", provider["id"])]
    verified = await inbox(h, provider["id"])
    assert (verified["id"], verified["status"], verified["attempts"]) == (pending["id"], "DONE", 1)
    [movement] = await query(
        h,
        """SELECT id,kind,provider_id,attempt_id,amount_minor,currency,credited
           FROM app.payment_movements WHERE (workspace_id,provider_id)=(:w,:payment)""",
        w=A,
        payment=provider["id"],
    )
    assert (
        movement["kind"],
        movement["attempt_id"],
        movement["amount_minor"],
        movement["currency"],
        movement["credited"],
    ) == (
        "PAYMENT",
        checkout["attempt_id"],
        amount_minor,
        "RUB",
        True,
    )
    assert (await counts(h))["appointments"] == 0
    jobs = await drain(h, booked.worker, before_reminder=True)
    [visit] = await query(
        h,
        """SELECT r.appointment_id,r.hold_id,r.obligation_id,r.attempt_id,r.issue,r.credited_minor,
                  r.message_id,r.outbox_id,a.session_id,a.allocation_id,a.status,a.visit_start,a.visit_end,
                  m.text AS confirmation,b.status AS delivery,j.status AS job_status
           FROM platform.paid_hold_results r
           LEFT JOIN app.appointments a ON (a.workspace_id,a.id)=(r.workspace_id,r.appointment_id)
           LEFT JOIN app.outbox_events b ON (b.workspace_id,b.id)=(r.workspace_id,r.outbox_id)
           LEFT JOIN app.messages m ON (m.workspace_id,m.id)=(r.workspace_id,r.message_id)
           LEFT JOIN platform.messaging_jobs j ON (j.workspace_id,j.outbox_id)=(b.workspace_id,b.id)
           WHERE (r.workspace_id,r.hold_id)=(:w,:hold)""",
        w=A,
        hold=hold,
    )
    [receipt] = await query(
        h,
        """SELECT id,provider_movement_id,profile_version_id,kind,amount_minor,status
           FROM platform.fiscal_receipt_obligations WHERE (workspace_id,provider_movement_id)=(:w,:m)""",
        w=A,
        m=movement["id"],
    )
    assert (visit["status"], visit["issue"], visit["credited_minor"]) == (
        "CONFIRMED",
        None,
        amount_minor,
    )
    for key in ("hold_id", "obligation_id", "attempt_id", "session_id", "allocation_id"):
        assert visit[key] == checkout[key]
    assert (visit["delivery"], visit["job_status"]) == ("SENT", "SUCCEEDED")
    assert (receipt["kind"], receipt["amount_minor"], receipt["status"]) == (
        "PREPAYMENT",
        amount_minor,
        "REQUIRED",
    )
    totals = await counts(h)
    assert all(
        totals[key] == 1
        for key in ("payment_movements", "appointments", "fiscal_receipt_obligations")
    )
    record(
        "paid",
        inbox=verified["id"],
        movement=dict(movement),
        visit={key: value for key, value in visit.items() if key != "confirmation"},
        receipt=dict(receipt),
        counts=totals,
        payment_get=len(shop.verified_gets),
    )
    return SimpleNamespace(
        visit=visit,
        receipt=receipt,
        movement=movement,
        checkout=checkout,
        jobs=jobs,
        replay_payment=lambda: notify(client, provider["id"]),
    )


async def no_deposit_visit(h, session, booked):
    result = booked.choice["result"]
    record("no_deposit_choice", result=result, delivery=booked.choice["delivery_status"])
    assert (result["outcome"], booked.choice["delivery_status"]) == ("CONFIRMED", "SENT")
    [visit] = await query(
        h,
        """SELECT a.id AS appointment_id,a.session_id,a.hold_id,a.allocation_id,a.status,
                  a.visit_start,a.visit_end,o.id AS outbox_id,o.message_id,m.text AS confirmation
           FROM app.appointments a JOIN app.outbox_events o ON o.workspace_id=a.workspace_id
           JOIN app.messages m ON (m.workspace_id,m.id)=(o.workspace_id,o.message_id)
           WHERE (a.workspace_id,a.id,o.id)=(:w,:a,:o) AND o.status='SENT'""",
        w=A,
        a=result["appointment_id"],
        o=booked.choice["outbox_id"],
    )
    assert (visit["status"], visit["confirmation"]) == ("CONFIRMED", booked.choice["text"])
    for key in ("hold_id", "allocation_id", "session_id"):
        assert str(visit[key]) == result[key]
    totals = await counts(h)
    assert totals["appointments"] == 1
    assert all(
        totals[key] == 0
        for key in (
            "payment_obligations",
            "payment_checkout_attempts",
            "payment_movements",
            "fiscal_receipt_obligations",
        )
    )
    assert not session.shop.requests and not session.shop.verified_gets
    record(
        "none_visit",
        **{key: value for key, value in visit.items() if key != "confirmation"},
        counts=totals,
        shop_calls=0,
    )
    return visit


@asynccontextmanager
async def verify_reminder(h, session, booked, visit, jobs, *, replay_payment=None):
    for key in ("visit_start", "visit_end"):
        assert visit[key] == datetime.fromisoformat(booked.option[key])
    assert str(visit["session_id"]) == booked.agreement["session_id"]
    [confirmation] = [
        message for message in session.wire.sent if message["text"] == visit["confirmation"]
    ]
    before = await counts(h)
    calls = list(session.wire.calls)
    shop_calls = list(session.shop.requests), list(session.shop.verified_gets)
    if replay_payment is not None:
        assert await replay_payment() == 200
    worker, model = booked.start()
    assert await drain(h, worker, before_reminder=True) == jobs
    assert await counts(h) == before and session.wire.calls == calls and not model.requests
    assert (session.shop.requests, session.shop.verified_gets) == shop_calls

    goal = await reminder(h, visit["appointment_id"])
    assert goal["due_at"] == visit["visit_start"] - timedelta(minutes=30)
    assert goal["policy_revision"] == 1 and goal["job_status"] == "READY"
    assert goal["available_at"] == goal["due_at"] and goal["outbox_id"] is None
    inbound_at = await scalar(
        h, "SELECT last_client_inbound_at FROM app.conversations WHERE id=:c", c=session.cid
    )
    assert goal["due_at"] + timedelta(seconds=5) < inbound_at + timedelta(hours=24)
    delivered = [len(session.wire.reminders)]
    async with reminder_clock(h, goal["due_at"] + timedelta(seconds=1)):
        after = await drain(h, worker)
        done = await reminder(h, visit["appointment_id"])
        delivered.append(len(session.wire.reminders))
        assert done["id"] == goal["id"] and done["due_at"] == goal["due_at"]
        assert (
            done["appointment_id"] == visit["appointment_id"]
            and done["outbox_id"] != visit["outbox_id"]
        )
        assert (done["delivery"], done["job_status"], done["skip_reason"]) == (
            "SENT",
            "SUCCEEDED",
            None,
        )
        [external] = session.wire.reminders
        assert external["text"] == done["text"] and external["chat_id"] == confirmation["chat_id"]
        calls = list(session.wire.calls)
        totals = await counts(h)
        await session.send(booked.event)
        if replay_payment is not None:
            assert await replay_payment() == 200
        assert await drain(h, session.delivery_worker()) == after
        delivered.append(len(session.wire.reminders))
        assert delivered == [0, 1, 1] and session.wire.calls == calls
        assert (session.shop.requests, session.shop.verified_gets) == shop_calls and await counts(
            h
        ) == totals
        assert await reminder(h, visit["appointment_id"]) == done
        record(
            "reminder",
            goal=goal["id"],
            appointment=done["appointment_id"],
            message=done["message_id"],
            outbox=done["outbox_id"],
            due=goal["due_at"],
            delivered=delivered,
            counts=totals,
        )
        yield done


async def owner_browser(app, auth, evidence):
    frontend = Path(__file__).resolve().parents[1] / "frontend"
    assert (frontend / "dist" / "index.html").is_file(), "Build the checked-out frontend first"
    if not any(getattr(route, "name", None) == "m11-1b-console" for route in app.routes):
        app.mount("/", StaticFiles(directory=frontend / "dist", html=True), name="m11-1b-console")
    origin = auth.settings.auth_origins[0]
    password = auth.password.get_secret_value()
    payload = json.dumps(
        evidence | {"origin": origin, "login": LOGIN, "password": password}, default=str
    )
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
            env = {key: value for key, value in os.environ.items() if key != "LD_PRELOAD"}
            process = await asyncio.create_subprocess_exec(
                "node",
                str(frontend / "e2e" / "m11-1b.mjs"),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=env,
            )
            try:
                async with asyncio.timeout(120):
                    stdout, stderr = await process.communicate(payload.encode())
            finally:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
            output = (stdout + stderr).decode(errors="replace").replace(password, "[redacted]")
            output = re.sub(
                r"https://(?:yoomoney|yookassa)\.ru/[^\s'\"<>]+", "[checkout-url]", output
            )
            assert process.returncode == 0, output
            reports = [json.loads(line) for line in stdout.splitlines()]
            assert {(row["profile"], row["phase"]) for row in reports} == {
                ("desktop", "initial"),
                ("desktop", "reload"),
                ("narrow", "initial"),
                ("narrow", "reload"),
            }
            for row in reports:
                record("chromium", **row)
        finally:
            server.should_exit = True
            await serving


async def show_booking(auth, session, booked, visit, reminder, payment):
    material = booked.agreement["quote"]["material"]
    start = visit["visit_start"].astimezone(ZONE)
    end = visit["visit_end"].astimezone(ZONE)
    await owner_browser(
        session.app,
        auth,
        {
            "workspace": A,
            "business": BA,
            "client": material["client_id"],
            "conversation": session.cid,
            "request": material["request_id"],
            "order": booked.agreement["order_id"],
            "session": booked.agreement["session_id"],
            "quote_code": booked.agreement["quote"]["code"],
            "appointment": visit["appointment_id"],
            "day": start.date().isoformat(),
            "timezone": ZONE.key,
            "start_time": start.strftime("%H:%M"),
            "end_time": end.strftime("%H:%M"),
            "confirmation": visit["message_id"],
            "confirmation_text": visit["confirmation"],
            "reminder": reminder["message_id"],
            "reminder_text": reminder["text"],
            "payment": None
            if payment is None
            else {
                "obligation": payment.checkout["obligation_id"],
                "movement": payment.movement["id"],
                "amount_minor": payment.movement["amount_minor"],
                "receipt": payment.receipt["id"],
                "receipt_status": payment.receipt["status"],
            },
        },
    )
