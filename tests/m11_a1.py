"""M11.1A first uninterrupted TEST journey. Explicit invocation, isolated asm_test only."""

import asyncio
import base64
import hashlib
import json
import os
from contextlib import AsyncExitStack, aclosing
from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace
from uuid import UUID, uuid4

import httpx
import pytest
from asm.ai.contracts import (
    IntakeGatewayConfig,
    SchedulingIntentGatewayConfig,
    validate_conversation_result,
)
from asm.ai.runtime_settings import IntakeRuntimeSettings
from asm.ai.vision import VisionClient, pixels
from asm.files.provider import ChannelImageProvider
from asm.files.transfer import FetchTransfer
from asm.files.validation import decode_image
from asm.foundation import create_app, create_worker
from asm.messaging.worker import Worker
from m5_knowledge_search_fixtures import (
    ControlledEmbeddings,
    WireBytes,
    owner_unit,
    publication,
    wire_response,
)
from m7_scheduling_fixtures import POLICY
from m8_fiscal_fixtures import seed_fiscal_profile
from m8_payment_checkout_fixtures import ProviderWire, checkout_worker
from m8_payment_obligation_fixtures import fixed_price, terms
from test_m2_1_postgres import query
from test_m3_1_native_context_postgres import reconcile_body, scalar
from test_m3_1_provenance_postgres import raw
from test_m4_agent import config
from test_m4_reply_rights_postgres import telegram
from test_m5_intake_v7_integration_postgres import session
from test_m5_vision_pixels import body, observation, source
from test_m6_agent_intents_postgres import FLOWER, IntentModel
from test_m6_owner_decisions_postgres import owner_get, owner_post
from test_m6_pricing_postgres import sign_in
from test_m6_quote_delivery_postgres import delivery
from test_m7_scheduling_intents_postgres import PROFILE
from test_m9_appointment_reminder_postgres import ZONE, TelegramWire, enable_policy
from test_m9_appointment_reminder_postgres import approval_pg as approval_pg
from test_m9_appointment_reminder_postgres import assessment_pg as assessment_pg
from test_m9_appointment_reminder_postgres import auth as auth
from test_m9_appointment_reminder_postgres import db as db
from test_m9_appointment_reminder_postgres import intake_pg as intake_pg
from test_m9_appointment_reminder_postgres import portfolio_runtime_pg as portfolio_runtime_pg
from test_m9_appointment_reminder_postgres import pricing_pg as pricing_pg
from test_m9_appointment_reminder_postgres import scheduling_pg as scheduling_pg
from test_m9_appointment_reminder_postgres import search_pg as search_pg
from test_m9_appointment_reminder_postgres import seeded as seeded
from test_m9_appointment_reminder_postgres import service_request_pg as service_request_pg
from test_tenancy_postgres import BA, A

pytestmark = pytest.mark.integration

PHOTO = "a1-photo"
TEXT = "Хочу тату: flower forearm 20 mm linework. Прикладываю референс."
KNOWLEDGE = "A1KB При записи на консультацию по татуировке можно приложить фото к описанию."
TABLES = (
    "app.clients",
    "app.conversations",
    "app.messages",
    "app.file_objects",
    "platform.vision_analyses",
    "platform.ai_runs",
    "app.service_requests",
    "app.service_assessments",
    "app.price_calculations",
    "app.quotes",
    "app.service_orders",
    "app.service_sessions",
    "app.reservation_holds",
    "app.payment_obligations",
    "app.payment_checkout_attempts",
    "app.payment_movements",
    "app.appointments",
    "platform.appointment_reminders",
    "platform.fiscal_receipt_obligations",
)


def log(event, **fields):
    print(
        "M11.1A",
        json.dumps({"event": event, **fields}, default=str, ensure_ascii=False),
        flush=True,
    )


async def counts(h):
    projections = ",".join(
        f"(SELECT count(*) FROM {t} WHERE workspace_id=:w) AS {t.split('.')[1]}" for t in TABLES
    )
    return dict((await query(h, "SELECT " + projections, w=A))[0])


class A1Model(IntentModel):
    """Record the actual model boundary, including schema validation of the test answer."""

    async def complete(self, request):
        answer = await super().complete(request)
        self.answer = validate_conversation_result(request.config, json.loads(answer.output_json))
        return answer


class Wire(TelegramWire):
    def __init__(self):
        super().__init__()
        self.photo = source(metadata=False)
        self.calls = []
        self.vision_calls = 0
        self.derivative = None

    async def request(self, request):
        method = request.url.path.rsplit("/", 1)[-1]
        self.calls.append(method)
        if method == "getFile":
            assert json.loads(request.content) == {"file_id": PHOTO}
            return httpx.Response(
                200, json={"ok": True, "result": {"file_id": PHOTO, "file_path": "photos/a1.png"}}
            )
        if method == "a1.png":
            assert request.method == "GET"
            return httpx.Response(200, stream=WireBytes(self.photo))
        return await super().request(request)

    async def vision(self, request):
        self.vision_calls += 1
        image = json.loads(request.content)["messages"][1]["content"][1]["image_url"]["url"]
        assert image.startswith("data:image/png;base64,")
        data = base64.b64decode(image.partition(",")[2], validate=True)
        assert data == pixels(self.photo, decode_image(self.photo)).content
        self.derivative = hashlib.sha256(data).hexdigest()
        return wire_response(body())


async def prepare(h, embeddings):
    bundle = terms("FIXED_DEPOSIT", fixed_price(400_000), amount=50_000)
    receipt, state, _ = await publication(h, [KNOWLEDGE], embeddings, bundle=bundle)
    async with owner_unit(h) as u:
        snap = await u.scheduling_owner_read(BA, "consultation", None)
        await u.scheduling_owner_command(
            BA,
            "consultation",
            "schedule",
            {
                "expected_version": snap["schedule_version"],
                "timezone": ZONE.key,
                "week": [
                    {"weekday": day, "start_minute": 945, "end_minute": 1200} for day in range(7)
                ],
            },
        )
        snap = await u.scheduling_owner_read(BA, "consultation", None)
        await u.scheduling_owner_command(
            BA,
            "consultation",
            "policy",
            {k: v for k, v in POLICY.items() if k != "action"}
            | {"expected_version": snap["schedule_version"], "buffer_before_minutes": 15},
        )
        snap = await u.scheduling_owner_read(BA, "consultation", None)
    await enable_policy(h, late=30)
    fiscal = await seed_fiscal_profile(h)
    published = dict(
        activation=state["activation_version"],
        source=state["sources"][0]["head"]["revision_id"],
        build=state["builds"][0]["build_id"],
        release=receipt["result"]["release_id"],
    )
    log("setup", business=BA, schedule=snap["schedule_version"], fiscal=fiscal, **published)
    return published


async def resume(owner, token, cid):
    prefix = f"/api/v1/workspaces/{A}/conversations/{cid}"
    control = await owner_get(owner, prefix + "/control")
    assert control["control_mode"] == "HUMAN"
    context = await owner_get(owner, prefix + "/human-context")
    log(
        "greeting",
        conversation=cid,
        client=control["client_id"],
        mode=control["control_mode"],
        blockers=context["resume_blockers"],
    )
    await owner_post(
        owner,
        prefix + "/human-context/reconcile",
        token | {"Idempotency-Key": str(uuid4())},
        reconcile_body(context, disposition="CANONICAL_SUFFICIENT"),
    )
    control = await owner_get(owner, prefix + "/control")
    result = await owner_post(
        owner,
        prefix + "/resume",
        token | {"Idempotency-Key": str(uuid4())},
        {
            "expected_" + k: control[k]
            for k in ("client_id", "control_generation", "context_version")
        },
    )
    assert result["result"]["accepted_mode"] == "AI"
    log(
        "resume",
        generation=result["result"]["accepted_generation"],
        receipt=result["result"]["receipt_id"],
    )
    return result["result"]


async def runtime(h, cid, tg, embeddings, files, checkout, control, vision, stack):
    # Only the EVAL_ONLY connection is configured here, once the subject IDs exist.
    profile = "SYNTHETIC_INTAKE_V1" if control else PROFILE
    admission = await session(h, cid, profile=profile)
    gateway = IntakeGatewayConfig if control else SchedulingIntentGatewayConfig
    cfg = gateway.model_validate(
        config(cost_budget=Decimal("4.20")).model_dump()
        | {
            "prompt_revision": "conversation_v7" if control else "conversation_v9",
            "schema_revision": "conversation_result_v3" if control else "conversation_result_v5",
        }
    )
    log("runtime", profile=profile, prompt=cfg.prompt_revision, schema=cfg.schema_revision)
    settings = IntakeRuntimeSettings(
        session_id=UUID(admission["session_id"]),
        workspace_id=A,
        business_id=BA,
        client_id=UUID(admission["client_id"]),
        conversation_id=cid,
        data_profile=profile,
        expires_at=datetime.fromisoformat(admission["expires_at"]),
        max_calls=4,
        max_cost=Decimal(10),
        config=cfg,
    )

    def start():
        model = A1Model(cfg.route)
        configured = create_worker(
            h.kernel,
            h.adapter,
            environment="TEST",
            intake_settings=settings,
            ai_telegram=tg,
            ai_embeddings=embeddings.client,
            model=lambda: model,
            portfolio_storage=h.store,
            ai_vision=vision,
        )
        stack.push_async_callback(configured.ai.database.turn_vision.close)
        h.intake_workers.append(configured)
        return Worker(
            h.kernel,
            h.adapter,
            files=files,
            telegram=tg,
            ai=configured.ai,
            portfolio_delivery=configured.portfolio_delivery,
            checkout=checkout,
            fiscal_receipts=True,
        ), model

    return start


async def drain(h, worker):
    # Let PostgreSQL's real debounce deadline elapse. No forced claims or clock changes.
    async with asyncio.timeout(20):
        while True:
            worked = await worker.run_once()
            if worker.ai is not None:
                worked = await worker.run_once(ai_only=True) or worked
            if worked:
                continue
            jobs = await query(
                h,
                """SELECT id,kind,step,status,attempt_count,error_code,turn_outcome
                FROM platform.messaging_jobs WHERE workspace_id=:w ORDER BY created_at""",
                w=A,
            )
            if jobs and all(j["status"] in ("SUCCEEDED", "DEAD") for j in jobs):
                return jobs
            await asyncio.sleep(0.1)


def check_context(model, run, published, control):
    assert len(model.requests) == 1
    contexts = [
        json.loads(m.text) for m in model.requests[0].request.messages if m.role == "context"
    ]
    knowledge = next(v for v in contexts if v.get("revision") == "business_knowledge_v3")
    intake = next(v for v in contexts if v.get("revision") == "conversation_intake_v1")
    [caption] = intake["sources"]
    assert caption["text"] == TEXT and caption["message_id"] == run["media_pin"]["message_id"]
    if not control:
        (intent,) = model.answer.intents
        assert intent.name == "prepare_service_request"
        assert intent.name in next(
            v["available_intents"] for v in contexts if "available_intents" in v
        )
        assert intent.source.message_id == caption["message_id"]
        assert intent.source.source_version == caption["source_version"]
    cfg = knowledge["configuration"]
    assert cfg["status"] == "PUBLISHED" and cfg["activation_version"] == published["activation"]
    assert cfg["structured_rules_authoritative"]
    service = next(s for s in cfg["services"] if s["id"] == "consultation")
    assert service["price"] == fixed_price(400_000)
    assert service["deposit"] == {"mode": "FIXED_DEPOSIT", "amount_minor": 50_000, "percent": None}
    assert service["duration"] == {"mode": "FIXED", "minutes": 65, "rule_note": None}
    pin = run["search_pin"]
    assert (pin["business_id"], pin["release_id"], pin["build_id"]) == (
        str(BA),
        published["release"],
        published["build"],
    )
    assert knowledge["search"]["status"] == "RESULTS"
    [fragment] = knowledge["search"]["fragments"]
    assert fragment["revision_id"] == published["source"] and fragment["text"] == KNOWLEDGE
    assert fragment["authority"] == "OWNER_CONFIRMED_EXPLANATION"
    log(
        "model_input",
        analysis=knowledge["analysis"]["status"],
        chunk=fragment["chunk_id"],
        source_version=caption["source_version"],
        answer=model.answer.kind,
    )
    return knowledge["analysis"]


async def verify_analysis(h, wire, view, pin):
    assert wire.vision_calls == 1 and wire.derivative is not None
    [record] = await query(
        h,
        """SELECT id,client_id,conversation_id,message_id,file_id,source_sha256,
        derivative_sha256,state,applied_at,invalidated_at FROM platform.vision_analyses
        WHERE workspace_id=:w AND business_id=:b AND source_kind='CLIENT_REFERENCE'""",
        w=A,
        b=BA,
    )
    assert record["state"] == "SUCCESS" and record["applied_at"] and not record["invalidated_at"]
    for field in ("client_id", "conversation_id", "file_id", "message_id", "source_sha256"):
        assert str(record[field]) == pin[field]
    assert record["derivative_sha256"] == wire.derivative
    current = view["media_pin"]
    for field in ("file_id", "file_version", "message_id", "message_version", "source_sha256"):
        assert current[field] == pin[field]
    assert current["analysis_id"] == str(record["id"]) and current["analysis_sha256"]
    public = view["vision_analysis"]
    assert public["state"] == "SUCCESS" and public["applied"]
    assert (
        public["analysis_id"] == current["analysis_id"]
        and public["analysis_sha256"] == current["analysis_sha256"]
    )
    assert public["result"] == observation()


async def verify_service_request(h, owner, run, model, wire, totals):
    assert run["result"] == "no_reply" and model.answer.reason == "REQUEST_PREPARATION"
    [effect] = await query(
        h,
        """SELECT request_id,request_revision,source_message_id,quote_id,approval_id,phase
        FROM platform.service_request_agent_intents WHERE (workspace_id,run_id)=(:w,:run)""",
        w=A,
        run=run["id"],
    )
    assert effect["phase"] == "DONE" and effect["approval_id"] is None
    request_id = str(effect["request_id"])
    pin = run["media_pin"]
    [intent] = model.answer.intents
    assert str(effect["source_message_id"]) == intent.source.message_id == pin["message_id"]
    endpoint = (
        f"/api/v1/workspaces/{A}/businesses/{BA}/intake"
        f"/conversations/{pin['conversation_id']}/service-requests"
    )
    [card] = (await owner_get(owner, endpoint + "/cards"))["items"]
    detail = await owner_get(owner, f"{endpoint}?request_id={request_id}")
    identity = {
        "workspace_id": str(A),
        "business_id": str(BA),
        "client_id": pin["client_id"],
        "conversation_id": pin["conversation_id"],
        "request_id": request_id,
        "revision": str(effect["request_revision"]),
    }
    assert {key: detail[key] for key in identity} == identity
    assert card["request_id"] == request_id and card["revision"] == detail["revision"]
    assert card["intent_source"] == detail["intent_source"] == intent.source.model_dump(mode="json")
    assert {fact["field"]: fact["value"] for fact in detail["facts"]} == FLOWER
    for fact in detail["facts"]:
        assert fact["status"] == "client-stated" and not fact["conflict"]
        assert fact["source"]["message_id"] == pin["message_id"]
        assert fact["source"]["source_version"] == intent.source.source_version

    quote_view = await owner_get(owner, f"{endpoint}/{request_id}/quote")
    quote = quote_view["quote"]
    assert quote["quote_id"] == str(effect["quote_id"])
    material = quote["material"]
    assert (
        material["request_id"] == request_id and material["request_revision"] == detail["revision"]
    )
    assert (material["amount_minor"], material["occupied_minutes"]) == (400_000, 65)
    assert material["deposit"] == {"mode": "FIXED_DEPOSIT", "amount_minor": 50_000, "percent": None}
    assert quote_view["status"] == "SENT"
    [sent] = wire.sent
    dispatch = await delivery(h, quote)
    assert dispatch["status"] == "SENT" and dispatch["job_status"] == "SUCCEEDED"
    assert dispatch["message_id"] and dispatch["outbox_id"] and dispatch["send_job_id"]
    assert sent["text"] == dispatch["text"] == quote["text"]
    assert all(
        totals[key] == 1
        for key in ("service_requests", "service_assessments", "price_calculations", "quotes")
    )
    assert all(
        totals[key] == 0
        for key in (
            "service_orders",
            "service_sessions",
            "reservation_holds",
            "payment_obligations",
            "payment_checkout_attempts",
            "payment_movements",
            "appointments",
            "appointment_reminders",
            "fiscal_receipt_obligations",
        )
    )
    log(
        "owner_request",
        **identity,
        run_id=run["id"],
        source=detail["intent_source"],
        fact_fields=sorted(FLOWER),
        file_id=pin["file_id"],
        analysis_id=pin["analysis_id"],
        assessment_id=material["assessment_id"],
        price_calculation_id=material["price_calculation_id"],
        quote_id=quote["quote_id"],
        outbox_id=dispatch["outbox_id"],
        send_job_id=dispatch["send_job_id"],
        delivery=dispatch["status"],
    )
    return endpoint, detail


async def test_m11_a1_reference_before_first_generation(scheduling_pg, auth, monkeypatch):
    h = scheduling_pg
    assert await scalar(h, "SELECT version_num FROM platform.alembic_version") == "0057"
    embeds = ControlledEmbeddings()
    wire = Wire()
    shop = ProviderWire()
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
            portfolio_embeddings=embeds.client,
            knowledge_embeddings=embeds.client,
        )
        await stack.enter_async_context(app.router.lifespan_context(app))
        client = await stack.enter_async_context(
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url=auth.settings.auth_origins[0]
            )
        )
        owner = SimpleNamespace(client=client, password=auth.password)
        token = await sign_in(owner)
        published = await prepare(h, embeds)
        payment, adapter = await checkout_worker(h, shop, telegram_client=tg)
        await stack.enter_async_context(aclosing(adapter))
        files = FetchTransfer(h.files, h.kernel, ChannelImageProvider(h.provider, tg), h.store)
        stack.push_async_callback(files.close)
        bare = Worker(h.kernel, h.adapter, telegram=tg, files=files)
        initial = await counts(h)
        log("before", counts=initial)
        assert not any(initial.values())

        async def send(update):
            r = await client.post(
                "/webhooks/telegram",
                json=update,
                headers={
                    "X-Telegram-Bot-Api-Secret-Token": tg.settings.webhook_secret.get_secret_value()
                },
            )
            assert r.status_code == 200
            assert r.json() == {"ok": True}

        await send(raw(value="Здравствуйте!"))
        greeting = await drain(h, bare)
        assert all(j["status"] == "SUCCEEDED" for j in greeting)
        cid = await scalar(h, "SELECT id FROM app.conversations WHERE workspace_id=:w", w=A)
        accepted = await resume(owner, token, cid)
        control = os.getenv("ASM_M11_A1_V7_CONTROL") == "1"
        start = await runtime(h, cid, tg, embeds, files, payment.checkout, control, vision, stack)
        worker, model = start()
        value = raw(100002, 502, photo=PHOTO, value=TEXT)
        value["business_message"]["photo"][0].update(width=64, height=96)
        await send(value)
        jobs = await drain(h, worker)
        [generation] = [j for j in jobs if j["step"] == "AI_GENERATE"]
        assert all(j["status"] == "SUCCEEDED" for j in jobs if j != generation)
        [run] = await query(
            h,
            """SELECT r.id,r.job_id,r.client_id,r.resume_receipt_id,r.search_pin,
            r.media_pin,r.control_generation,r.turn_id,t.ingress_control_mode,r.result->>'kind' AS result
            FROM platform.ai_runs r JOIN app.conversation_turns t ON (t.workspace_id,t.id)=(r.workspace_id,r.turn_id)
            WHERE r.workspace_id=:w AND r.business_id=:b AND r.conversation_id=:cid""",
            w=A,
            b=BA,
            cid=cid,
        )
        assert run["job_id"] == generation["id"] and run["ingress_control_mode"] == "AI"
        assert (
            str(run["client_id"]) == accepted["client_id"]
            and str(run["resume_receipt_id"]) == accepted["receipt_id"]
        )
        assert str(run["control_generation"]) == accepted["accepted_generation"]
        url = f"/api/v1/workspaces/{A}/businesses/{BA}/portfolio/conversations/{cid}"
        view = await owner_get(owner, url)
        pin = run["media_pin"]
        assert view["vision_mode"] == "CONTROLLED" and view["media_pin"] == pin
        assert pin["client_id"] == accepted["client_id"] and pin["conversation_id"] == str(cid)
        [file] = await query(
            h,
            """SELECT f.id,f.message_id,f.sha256,f.status,m.text,m.image_file_id
            FROM app.file_objects f JOIN app.messages m
            ON (f.workspace_id,f.conversation_id,f.message_id)=(m.workspace_id,m.conversation_id,m.id)
            WHERE f.conversation_id=:cid AND f.workspace_id=:w""",
            cid=cid,
            w=A,
        )
        assert file["text"] == TEXT and file["image_file_id"] == PHOTO
        assert pin["file_id"] == str(file["id"]) and pin["message_id"] == str(file["message_id"])
        assert pin["availability"] == file["status"] == "READY"
        assert pin["source_sha256"] == file["sha256"] == hashlib.sha256(wire.photo).hexdigest()
        assert h.store.puts == 1 and wire.calls.count("getFile") == wire.calls.count("a1.png") == 1
        assert [(method, path) for method, path, *_ in shop.requests] == [("GET", "/v3/payments")]
        counts_at_stop = await counts(h)
        log(
            "automatic",
            run=run["id"],
            turn=run["turn_id"],
            job=dict(generation),
            pin=pin,
            counts=counts_at_stop,
            telegram=wire.calls,
            vision=wire.vision_calls,
            model=len(model.requests),
            embeddings=len(embeds.requests),
            shop_get=len(shop.requests),
            shop_objects=len(shop.objects),
        )
        analysis = check_context(model, run, published, control)
        if control:
            assert (
                generation["status"] == "SUCCEEDED"
                and run["result"] == "reply"
                and len(wire.sent) == 1
            )

        if wire.vision_calls == 0 and counts_at_stop["vision_analyses"] == 0:
            assert pin["analysis_id"] is None and view["vision_analysis"] is None
            assert analysis["status"] == "UNAVAILABLE" and analysis["result"] is None
            # Isolate storage, image decoding and the controlled Vision transport.
            # The journey ended above. Never continue from this owner action.
            result = await owner_post(owner, url + "/analysis", token, {"schema_version": 1})
            diagnostic = await owner_get(owner, url)
            await verify_analysis(h, wire, diagnostic, pin)
            assert (
                result["outcome"] == "COMPLETE"
                and result["state"] == "SUCCESS"
                and result["applied"]
            )
            assert diagnostic["media_pin"]["analysis_id"] == result["analysis_id"]
            assert await counts(h) == counts_at_stop | {"vision_analyses": 1}
            log(
                "owner_diagnostic",
                vision=wire.vision_calls,
                model=len(model.requests),
                telegram=wire.calls,
                derivative=wire.derivative,
                **result,
            )
            pytest.fail(
                "C8-M11.1A-01: READY reference reached the first model call without automatic Vision"
            )

        await verify_analysis(h, wire, view, pin)
        assert analysis["status"] == "ANALYSED" and analysis["result"] == observation()
        assert analysis["analysis_id"] == pin["analysis_id"]
        assert analysis["source_sha256"] == pin["source_sha256"]
        assert analysis["derivative_sha256"] == wire.derivative
        assert generation["status"] == "SUCCEEDED"
        if not control:
            endpoint, detail = await verify_service_request(
                h, owner, run, model, wire, counts_at_stop
            )
            transport = list(wire.calls)
            shop_requests = len(shop.requests)
            await send(value)
            assert await drain(h, worker) == jobs
            restarted, new_model = start()
            assert await drain(h, restarted) == jobs
            assert await counts(h) == counts_at_stop
            assert wire.calls == transport and wire.vision_calls == 1 and len(wire.sent) == 1
            assert (
                len(model.requests) == 1
                and not new_model.requests
                and len(shop.requests) == shop_requests
            )
            assert await owner_get(owner, f"{endpoint}?request_id={detail['request_id']}") == detail
            assert (await owner_get(owner, endpoint + "/cards"))["items"][0]["revision"] == detail[
                "revision"
            ]
            log(
                "restart_replay",
                request_id=detail["request_id"],
                revision=detail["revision"],
                vision=wire.vision_calls,
                model=len(model.requests),
                quote_deliveries=len(wire.sent),
                added_jobs=0,
                added_quotes=0,
                added_messages=0,
            )
