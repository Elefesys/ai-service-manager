"""C8-M11.1A-01 at the first model call with the actual 0056 job and authority."""

import asyncio
import json
from contextlib import AsyncExitStack, aclosing
from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

import httpx
import pytest
import pytest_asyncio
from asm.ai.contracts import IntakeGatewayConfig, SchedulingIntentGatewayConfig
from asm.ai.runtime_settings import IntakeRuntimeSettings
from asm.ai.vision import VisionClient
from asm.files.provider import ChannelImageProvider
from asm.files.transfer import FetchTransfer
from asm.foundation import create_worker
from asm.messaging.worker import Worker
from asm.telegram.database import TelegramIngress
from generic_pg_schema import assert_schema
from m5_knowledge_search_fixtures import db as db
from m5_knowledge_search_fixtures import publication
from m5_knowledge_search_fixtures import search_pg as search_pg
from m5_knowledge_search_fixtures import seeded as seeded
from m11_a1 import PHOTO, TEXT, A1Model, Wire, drain
from test_m2_1_postgres import query
from test_m2_1_schema_postgres import _migrate
from test_m2_3_db_postgres import EXTERNAL, OWNER
from test_m3_1_native_context_postgres import claim_job, reconcile, scalar
from test_m3_1_provenance_postgres import raw
from test_m4_agent import config
from test_m4_reply_rights_postgres import telegram
from test_m4_runtime_postgres import owner
from test_m5_intake_postgres import intake_pg as intake_pg
from test_m5_intake_v7_integration_postgres import session
from test_m5_portfolio_runtime_postgres import portfolio_runtime_pg as portfolio_runtime_pg
from test_m5_vision_pixels import observation
from test_m6_owner_decisions_postgres import approval_pg as approval_pg
from test_m6_pricing_postgres import pricing_pg as pricing_pg
from test_m6_service_assessments_postgres import assessment_pg as assessment_pg
from test_m6_service_requests_postgres import service_request_pg as service_request_pg
from test_m7_scheduling_intents_postgres import PROFILE
from test_tenancy_postgres import BA, A

pytestmark = pytest.mark.integration

CAPTION = "VisionMarker " + TEXT
KNOWLEDGE = "VisionMarker confirmed guidance for synthetic references."


class FirstModel(A1Model):
    async def complete(self, request):
        self.first_context = next(
            value
            for message in request.request.messages
            if message.role == "context"
            if (value := json.loads(message.text)).get("revision") == "business_knowledge_v3"
        )
        if self.at_call is not None:
            await self.at_call(self.first_context)
        return await super().complete(request)


@pytest_asyncio.fixture
async def flow(intake_pg):
    h = intake_pg
    wire = Wire()
    async with AsyncExitStack() as stack:
        tg = await stack.enter_async_context(aclosing(telegram(wire.request)))
        files = FetchTransfer(h.files, h.kernel, ChannelImageProvider(h.provider, tg), h.store)
        stack.push_async_callback(files.close)
        ingress = TelegramIngress(h.kernel, tg.settings.bot_id)
        await ingress.ingest_update(raw(value="Здравствуйте!"), uuid4())
        bare = Worker(h.kernel, h.adapter, telegram=tg, files=files)
        await drain(h, bare)
        cid = await scalar(h, "SELECT id FROM app.conversations WHERE workspace_id=:w", w=A)
        yield h, cid, wire, files, tg, ingress, bare, stack


def photo(update=100002, message=502):
    value = raw(update, message, photo=PHOTO, value=CAPTION)
    value["business_message"]["photo"][0].update(width=64, height=96)
    return value


async def compose(
    flow, *, v9=False, cost="4.20", session_cost="10", embeddings=None, response=None
):
    h, cid, wire, files, tg, _, _, stack = flow
    profile = PROFILE if v9 else "SYNTHETIC_INTAKE_V1"
    admission = await session(h, cid, profile=profile, cost=session_cost)
    model_config = (SchedulingIntentGatewayConfig if v9 else IntakeGatewayConfig).model_validate(
        config(cost_budget=Decimal(cost)).model_dump()
        | {
            "prompt_revision": "conversation_v9" if v9 else "conversation_v7",
            "schema_revision": "conversation_result_v5" if v9 else "conversation_result_v3",
        }
    )
    settings = IntakeRuntimeSettings(
        session_id=UUID(admission["session_id"]),
        workspace_id=A,
        business_id=BA,
        client_id=UUID(admission["client_id"]),
        conversation_id=cid,
        data_profile=profile,
        expires_at=datetime.fromisoformat(admission["expires_at"]),
        max_calls=4,
        max_cost=Decimal(session_cost),
        config=model_config,
    )

    def start():
        model = FirstModel(model_config.route)
        model.at_call = None
        configured = create_worker(
            h.kernel,
            h.adapter,
            environment="TEST",
            intake_settings=settings,
            ai_telegram=tg,
            ai_embeddings=embeddings,
            model=lambda: model,
            portfolio_storage=h.store,
            ai_vision=VisionClient(httpx.MockTransport(response or wire.vision)),
        )
        h.intake_workers.append(configured)
        stack.push_async_callback(configured.ai.database.turn_vision.close)
        return Worker(
            h.kernel,
            h.adapter,
            telegram=tg,
            files=files,
            ai=configured.ai,
            portfolio_delivery=configured.portfolio_delivery,
        ), model

    return start


async def enable(h, cid):
    await reconcile(h, cid)
    assert (await owner(h, cid))["result"]["accepted_mode"] == "AI"


async def queued(flow, worker, value):
    h, cid, _, _, _, ingress, _, _ = flow
    await ingress.ingest_update(value, uuid4())
    async with asyncio.timeout(10):
        while True:
            await worker.run_once()
            job = await scalar(
                h,
                "SELECT max(j.id::text) FROM platform.messaging_jobs j JOIN app.conversation_turns t "
                "ON (t.workspace_id,t.id)=(j.workspace_id,j.turn_id) "
                "WHERE t.conversation_id=:c AND j.step='AI_GENERATE' AND j.status='READY'",
                c=cid,
            )
            if job is not None:
                claim = await h.kernel.claim_job(worker.worker_id, ai=True)
                assert str(claim.job_id) == job
                return claim
            await asyncio.sleep(0.05)


async def analyses(h, cid):
    return await query(
        h,
        """SELECT id,workspace_id,business_id,client_id,conversation_id,message_id,
                file_id,message_version,file_version,source_sha256,derivative_sha256,
                state,applied_at,reserved_cost,created_by,
                encode(sha256(convert_to((completion->'result')::text,'UTF8')),'hex') AS analysis_sha256
              FROM platform.vision_analyses WHERE conversation_id=:c""",
        c=cid,
    )


@pytest.mark.parametrize("v9", [False, True], ids=["telegram-v7", "telegram-v9"])
@pytest.mark.usefixtures("approval_pg")
async def test_current_photo_and_published_knowledge_are_ready_before_first_model(flow, v9):
    h, cid, wire, _, _, ingress, _, _ = flow
    _, _, embeddings = await publication(h, [KNOWLEDGE])
    await enable(h, cid)
    start = await compose(flow, v9=v9, embeddings=embeddings.client)
    worker, model = start()
    first = []

    async def at_call(context):
        [record] = await analyses(h, cid)
        [run] = await query(h, "SELECT * FROM platform.ai_runs WHERE conversation_id=:c", c=cid)
        first.append((context, record, run, wire.vision_calls))

    model.at_call = at_call
    claim = await queued(flow, worker, photo())
    await worker.execute(claim)
    assert len(first) == len(model.requests) == wire.vision_calls == 1
    [(context, record, run, vision_calls)] = first
    assert vision_calls == 1
    pin = run["media_pin"]
    assert record["workspace_id"] == run["workspace_id"] == A
    assert record["business_id"] == run["business_id"] == BA
    assert record["conversation_id"] == run["conversation_id"] == cid
    assert record["client_id"] == run["client_id"] == UUID(pin["client_id"])
    for field in ("message_id", "message_version", "file_id", "file_version", "source_sha256"):
        assert str(record[field]) == pin[field]
    assert pin["analysis_sha256"] == record["analysis_sha256"]
    expected = {
        "status": "ANALYSED",
        "analysis_id": str(record["id"]),
        "source_sha256": record["source_sha256"],
        "derivative_sha256": wire.derivative,
        "result": observation(),
    }
    assert {key: context["analysis"][key] for key in expected} == expected
    assert record["derivative_sha256"] == wire.derivative
    assert record["state"] == "SUCCESS" and record["applied_at"] is not None
    assert context["configuration"]["status"] == "PUBLISHED"
    assert [fragment["text"] for fragment in context["search"]["fragments"]] == [KNOWLEDGE]
    assert await scalar(h, "SELECT count(*) FROM platform.portfolio_items") == 0
    replay = await ingress.ingest_update(photo(), uuid4())
    assert replay.code == "DUPLICATE"
    restarted, restarted_model = start()
    await restarted.execute(claim)
    assert not await restarted.run_once(ai_only=True)
    assert wire.vision_calls == 1 and not restarted_model.requests
    assert await analyses(h, cid) == [record]


@pytest.mark.parametrize(
    "mode", ["text", "human", "run-budget", "session-budget", "different-client"]
)
async def test_no_vision_for_an_ineligible_turn(flow, mode):
    h, cid, wire, _, _, ingress, bare, _ = flow
    if mode == "human":
        await ingress.ingest_update(photo(), uuid4())
        await drain(h, bare)
        await enable(h, cid)
    else:
        await enable(h, cid)
    start = await compose(
        flow,
        cost={"run-budget": "0.30", "session-budget": "3.88"}.get(mode, "4.20"),
        session_cost="3.88" if mode == "session-budget" else "10",
    )
    worker, model = start()
    event = raw(100003, 503, value=CAPTION) if mode in {"text", "human"} else photo()
    claim = await queued(flow, worker, event)
    if mode == "different-client":
        foreign_receipt = await ingress.ingest_update(
            raw(100004, 504, chat="882", sender="882"), uuid4()
        )
        await bare.execute(await claim_job(h, foreign_receipt.job_id))
        foreign = await scalar(h, "SELECT id FROM app.conversations WHERE id<>:c", c=cid)
        foreign_worker, _ = (await compose((h, foreign, *flow[2:])))()
        await foreign_worker.execute(claim)
    else:
        await worker.execute(claim)
    assert wire.vision_calls == 0 and not await analyses(h, cid)
    assert len(model.requests) == (1 if mode in {"text", "human"} else 0)


@pytest.mark.parametrize(
    "stage, change",
    [
        ("before", "takeover"),
        ("before", "generation"),
        ("before", "delete"),
        ("before", "replace"),
        ("before", "rights"),
        ("during", "delete"),
        ("during", "replace"),
        ("during", "generation"),
    ],
)
async def test_source_and_authority_rechecked_at_dispatch_and_apply(
    flow, monkeypatch, stage, change
):
    h, cid, wire, _, _, ingress, _, _ = flow
    await enable(h, cid)

    async def change_current():
        if change in {"takeover", "generation"}:
            assert (await owner(h, cid, "TAKEOVER"))["result"]["accepted_mode"] == "HUMAN"
            if change == "generation":
                await enable(h, cid)
        elif change == "rights":
            value = {
                "update_id": 100003,
                "business_connection": {
                    "id": EXTERNAL,
                    "user": {"id": int(OWNER), "is_bot": False},
                    "user_chat_id": int(OWNER),
                    "date": 1789990000,
                    "is_enabled": True,
                    "rights": {"can_reply": False},
                },
            }
            receipt = await ingress.ingest_update(value, uuid4())
            assert receipt.code == "ACCEPTED"
        else:
            value = raw(
                100003,
                502,
                kind="DELETE" if change == "delete" else "EDIT",
                photo="replacement" if change == "replace" else None,
            )
            receipt = await ingress.ingest_update(value, uuid4())
            change_claim = await claim_job(h, receipt.job_id)
            assert (await h.kernel.process_inbox(change_claim)).code == "MATERIAL_PROCESSED"

    read_original = h.store.get

    async def read(key):
        content = await read_original(key)
        await change_current()
        return content

    async def response(request):
        assert (
            await scalar(
                h,
                "SELECT count(*) FROM pg_stat_activity WHERE usename='asm_runtime' AND state='idle in transaction'",
            )
            == 0
        )
        if stage == "during":
            await change_current()
        return await wire.vision(request)

    start = await compose(flow, response=response)
    worker, model = start()
    claim = await queued(flow, worker, photo())
    if stage == "before":
        monkeypatch.setattr(h.store, "get", read)
    await worker.execute(claim)
    [record] = await analyses(h, cid)
    assert record["applied_at"] is None and not model.requests
    assert (record["state"], wire.vision_calls) == (
        ("ERROR", 0) if stage == "before" else ("SUCCESS", 1)
    )
    assert (
        await scalar(
            h,
            "SELECT media_pin->>'analysis_id' FROM platform.ai_runs WHERE job_id=:job",
            job=claim.job_id,
        )
        is None
    )


async def test_unknown_is_charged_and_restart_cannot_send_again(flow):
    h, cid, wire, _, _, ingress, _, _ = flow
    await enable(h, cid)

    async def unknown(_request):
        wire.vision_calls += 1
        raise httpx.ReadTimeout("unknown Vision outcome")

    start = await compose(flow, response=unknown)
    worker, model = start()
    claim = await queued(flow, worker, photo())
    await worker.execute(claim)
    [before] = await analyses(h, cid)
    assert (before["state"], before["reserved_cost"], before["applied_at"]) == (
        "UNKNOWN",
        Decimal("3.89"),
        None,
    )
    assert await scalar(
        h, "SELECT cost_reserved FROM platform.ai_runs WHERE job_id=:job", job=claim.job_id
    ) == Decimal("3.89")
    assert (await ingress.ingest_update(photo(), uuid4())).code == "DUPLICATE"
    restarted, restarted_model = start()
    await restarted.execute(claim)
    await drain(h, restarted)
    assert not model.requests and not restarted_model.requests and wire.vision_calls == 1
    assert await analyses(h, cid) == [before]


async def test_upgrade_populated_0055_preserves_reference_and_owner_analysis(flow):
    h, cid, wire, _, _, _, _, _ = flow
    await enable(h, cid)
    worker, _ = (await compose(flow, cost="0.30"))()
    claim = await queued(flow, worker, photo())
    await worker.execute(claim)
    from test_m5_portfolio_runtime_postgres import analyse

    await _migrate("downgrade", "0055")
    try:
        async with h.migrator.connect() as c:
            await assert_schema(c, "0055", "ops_recovery_schema_profile")
        await analyse(h, cid, behavior=wire.vision)
        before = await analyses(h, cid)
        assert len(before) == 1 and before[0]["applied_at"] is not None
        await _migrate("upgrade", "0056")
        assert await analyses(h, cid) == before
        async with h.migrator.connect() as c:
            await assert_schema(c, "0056", "turn_vision_schema_profile")
        assert await scalar(
            h,
            "SELECT turn_claim_hash IS NULL FROM platform.vision_analyses WHERE id=:id",
            id=before[0]["id"],
        )
    finally:
        await _migrate("upgrade", "0058")
