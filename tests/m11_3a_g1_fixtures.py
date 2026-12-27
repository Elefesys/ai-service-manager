"""Synthetic boundaries and read-only state for the G1 acceptance journey."""

import asyncio
import json
import re
import socket
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import m11_1b_fixtures
import m11_a1
import uvicorn
from m8_payment_obligation_fixtures import fixed_price, terms
from m11_1b_fixtures import journey
from m11_a1 import PHOTO, TEXT, A1Model, Wire
from m11_a1_fixtures import counts
from starlette.staticfiles import StaticFiles
from test_auth_postgres import LOGIN
from test_m2_1_postgres import query
from test_m3_1_native_context_postgres import reconcile_body
from test_m3_1_provenance_postgres import raw
from test_m6_owner_decisions_postgres import owner_get
from test_tenancy_postgres import A

OLD_FACT = "Размер 20 mm. Подтверждение мастера G1-R1."
CLARIFICATION = "Уточняю согласованный размер: 45 mm на предплечье."


def report(stage, **facts):
    print("G1", json.dumps({"stage": stage, **facts}, default=str, ensure_ascii=False), flush=True)


def event(update, message, value, *, photo=False):
    item = raw(update, message, value=value, photo=PHOTO if photo else None)
    item["business_message"]["date"] = int(datetime.now(UTC).timestamp())
    if photo:
        item["business_message"]["photo"][0].update(width=64, height=96)
    return item


class G1Model(A1Model):
    """Build outputs from the observed model input and keep bounded evidence of that input."""

    def __init__(self, route, wire):
        super().__init__(route)
        self.wire = wire
        self.seen = []

    async def complete(self, request):
        contexts = [json.loads(m.text) for m in request.request.messages if m.role == "context"]
        history = next(c for c in contexts if c.get("revision") == "conversation_context_v1")
        current = next(
            json.loads(m.text)["current"] for m in request.request.messages if m.role == "user"
        )
        intake = next(c for c in contexts if c.get("revision") == "conversation_intake_v1")
        [source] = intake["sources"]
        assert source["text"] == TEXT and history["owner_confirmed_text"] == OLD_FACT
        assert any(row["text"] == TEXT and row["origin"] == "CLIENT_INBOUND" for row in current)
        assert any("prepare_service_request" in c.get("available_intents", ()) for c in contexts)
        assert self.wire.vision_calls == 1
        response = await self.prepare_request(request)
        [intent] = self.answer.intents
        assert intent.name == "prepare_service_request"
        assert intent.source.model_dump(mode="json") == {
            key: source[key] for key in ("message_id", "source_version")
        }
        bound = {
            "message": source["message_id"],
            "source_version": source["source_version"],
            "context": "G1-R1",
            "result": intent.name,
            "vision": self.wire.vision_calls,
        }
        self.seen.append(bound)
        report("model_boundary", **bound)
        return response


def prefix(cid):
    return f"/api/v1/workspaces/{A}/conversations/{cid}"


def control_body(view):
    return {
        f"expected_{field}": view[field]
        for field in ("client_id", "control_generation", "context_version")
    }


async def owner_command(owner, token, path, body):
    key = str(uuid4())
    response = await owner.client.post(path, headers=token | {"Idempotency-Key": key}, json=body)
    status = response.status_code
    value = response.json()
    assert status == 200 and value["outcome"] == "ACCEPTED", (status, value.get("error"))
    return value["result"]


async def views(s):
    url = prefix(s.cid)
    control = await owner_get(s.owner, url + "/control")
    context = await owner_get(s.owner, url + "/human-context")
    items = (await owner_get(s.owner, url + "/messages"))["items"]
    for field in (
        "conversation_id",
        "client_id",
        "control_generation",
        "context_version",
        "control_mode",
    ):
        assert control[field] == context[field]
    assert control["conversation_id"] == str(s.cid)
    assert all(m["conversation_id"] == str(s.cid) for m in items)
    return control, context, items


@asynccontextmanager
async def open_case(h, auth, monkeypatch):
    wire = Wire()

    async def initial_resume(owner, token, cid):
        url = prefix(cid)
        context = await owner_get(owner, url + "/human-context")
        assert context["control_mode"] == "HUMAN" and context["policy"] == "ON"
        await owner_command(
            owner,
            token,
            url + "/human-context/reconcile",
            reconcile_body(context, value=OLD_FACT),
        )
        saved = await owner_get(owner, url + "/human-context")
        assert saved["control_mode"] == "HUMAN" and saved["current_revision"]["text"] == OLD_FACT
        resumed = await owner_command(owner, token, url + "/resume", control_body(saved))
        assert resumed["accepted_mode"] == "AI"
        report(
            "initial_resume",
            revision=saved["current_revision"]["revision_id"],
            **resumed,
        )
        return resumed

    monkeypatch.setattr(m11_1b_fixtures, "Wire", lambda: wire)
    monkeypatch.setattr(m11_1b_fixtures, "resume", initial_resume)
    monkeypatch.setattr(m11_a1, "A1Model", lambda route: G1Model(route, wire))
    async with journey(
        h,
        auth,
        monkeypatch,
        terms("NONE", fixed_price(400_000)),
        paid=False,
    ) as s:
        yield s


async def ai_claim(worker):
    async with asyncio.timeout(12):
        while True:
            if claim := await worker.database.claim_job(worker.worker_id + "-ai", ai=True):
                assert claim.kind == "PROCESS_TURN" and claim.step == "AI_GENERATE"
                return claim
            if not await worker.run_once():
                await asyncio.sleep(0.04)


async def snapshot(h, cid):
    async def rows(sql):
        return [dict(row) for row in await query(h, sql, w=A, c=cid)]

    return {
        "conversation": await rows("""
            SELECT id,business_id,client_id,connection_id,provider_chat_id,control_mode,control_generation,
                   version,human_context_revision_id
              FROM app.conversations WHERE (workspace_id,id)=(:w,:c)"""),
        "rights": await rows("""
            SELECT t.generation,t.can_reply,t.is_enabled
              FROM platform.telegram_connection_state t JOIN app.conversations c
                ON (t.workspace_id,t.connection_id)=(c.workspace_id,c.connection_id)
             WHERE (c.workspace_id,c.id)=(:w,:c)"""),
        "controls": await rows("""
            SELECT id,operation,previous_mode,accepted_mode,expected_generation,accepted_generation,
                   context_version,activation_fence_seq,actor_user_account_id,accepted_at,audit_event_id
              FROM platform.conversation_control_receipts
             WHERE (workspace_id,conversation_id)=(:w,:c) ORDER BY accepted_generation"""),
        "contexts": await rows("""
            SELECT id,previous_revision_id,revision_no,expected_generation,accepted_context_version,
                   actor_user_account_id,accepted_at,audit_event_id,reviewed_ingress_seq
              FROM platform.human_context_reconciliations
             WHERE (workspace_id,conversation_id)=(:w,:c) ORDER BY revision_no"""),
        "inbox": await rows("""
            SELECT id,event_id,status,result_code,message_id,completed_at,version
              FROM platform.inbox_events WHERE workspace_id=:w ORDER BY id"""),
        "messages": await rows("""
            SELECT m.id,m.direction,m.provider_message_id,m.provider_chat_id,m.version,
                   b.actor_user_account_id AS manual_author
              FROM app.messages m LEFT JOIN platform.messaging_command_receipts b
                ON (b.workspace_id,b.message_id)=(m.workspace_id,m.id)
             WHERE (m.workspace_id,m.conversation_id)=(:w,:c) ORDER BY m.id"""),
        "outbox": await rows("""
            SELECT id,message_id,kind,status,attempt_id,provider_message_id,error_code,version,completed_at
              FROM app.outbox_events WHERE workspace_id=:w ORDER BY id"""),
        "jobs": await rows("""
            SELECT id,kind,step,outbox_id,inbox_id,turn_id,turn_revision,status,error_code,turn_outcome,
                   attempt_count,lease_until,worker_id,last_attempt_id,last_outcome,completed_at,version
              FROM platform.messaging_jobs WHERE workspace_id=:w ORDER BY id"""),
        "turns": await rows("""
            SELECT id,revision,state,control_generation,activation_fence_seq FROM app.conversation_turns
             WHERE (workspace_id,conversation_id)=(:w,:c) ORDER BY id"""),
        "turn_messages": await rows("""
            SELECT message_id,turn_id,origin_inbox_id,turn_ingress_seq FROM app.conversation_turn_messages
             WHERE (workspace_id,conversation_id)=(:w,:c) ORDER BY turn_ingress_seq"""),
        "runs": await rows("""
            SELECT id,job_id,turn_id,turn_revision,resume_receipt_id,control_generation,
                   (binding->>'context_version')::bigint AS context_version,
                   snapshot#>>'{human_context,revision_id}' AS native_revision,
                   result->>'kind' AS result,selected_at,calls_used,media_pin
              FROM platform.ai_runs WHERE (workspace_id,conversation_id)=(:w,:c) ORDER BY id"""),
        "provider_calls": await rows("""
            SELECT run_id,sequence,completion->>'kind' AS result,reserved_at,completed_at
              FROM platform.ai_provider_calls WHERE workspace_id=:w ORDER BY run_id,sequence"""),
        "ai_deliveries": await rows("""
            SELECT job_id,turn_id,run_id,selected_kind,message_id,outbox_id,send_job_id,intent_context_version
              FROM platform.ai_deliveries WHERE workspace_id=:w ORDER BY job_id"""),
        "commercial": await counts(h),
    }


def counters(s, model):
    return {
        "model": len(model.requests),
        "vision": s.wire.vision_calls,
        "embeddings": len(s.embeddings.requests),
        "rights_get": s.wire.probes,
        "send": s.wire.calls.count("sendMessage"),
        "accepted": len(s.wire.sent),
        "shop": len(s.shop.requests),
    }


@asynccontextmanager
async def console(s, auth):
    frontend = Path(__file__).resolve().parents[1] / "frontend"
    assert (frontend / "dist/index.html").is_file(), "Build the checked-out frontend first"
    s.app.mount("/", StaticFiles(directory=frontend / "dist", html=True))
    origin = auth.settings.auth_origins[0]
    password = auth.password.get_secret_value()
    server = uvicorn.Server(
        uvicorn.Config(s.app, lifespan="off", log_config=None, access_log=False)
    )
    with socket.socket() as listener:
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        listener.bind(("127.0.0.1", urlsplit(origin).port))
        listener.listen()
        serving = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            async with asyncio.timeout(5):
                while not server.started:
                    await asyncio.sleep(0.02)
            process = await asyncio.create_subprocess_exec(
                "node",
                str(frontend / "e2e/m11-3a-g1.mjs"),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            errors = asyncio.create_task(process.stderr.read())

            async def receive():
                async with asyncio.timeout(50):
                    while True:
                        line = await process.stdout.readline()
                        if not line:
                            diagnostic = (
                                (await errors)
                                .decode(errors="replace")
                                .replace(password, "[redacted]")
                            )
                            raise AssertionError(
                                re.sub(r"https?://[^\s'\"<>]+", "[url]", diagnostic)
                            )
                        row = json.loads(line)
                        if "result" in row:
                            return row["result"]
                        report("chromium", **row)

            async def check(phase, **data):
                process.stdin.write(
                    (json.dumps({"phase": phase, **data}, default=str) + "\n").encode()
                )
                await process.stdin.drain()
                return await receive()

            try:
                assert (
                    await check(
                        "start",
                        origin=origin,
                        login=LOGIN,
                        password=password,
                        workspace=A,
                        conversation=s.cid,
                    )
                    == "ready"
                )
                yield check
                assert await check("finish") == "finished"
                assert await process.wait() == 0
            finally:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
                await errors
        finally:
            server.should_exit = True
            await serving
