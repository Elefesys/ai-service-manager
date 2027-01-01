"""Boundary adapters for a complete G1 journey on the R4 candidate."""

import asyncio
import json
import re
import socket
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import m11_1b_fixtures
import m11_a1
import uvicorn
from asm.ai.contracts import AdapterResponse, validate_conversation_result
from asm.files.provider import ChannelImageProvider
from asm.files.transfer import FetchTransfer
from asm.foundation import create_worker
from asm.messaging.database import MessagingDatabase
from asm.messaging.worker import Worker
from m8_payment_obligation_fixtures import fixed_price, terms
from m11_1b_fixtures import journey
from m11_3a_g1_fixtures import CLARIFICATION, OLD_FACT, TEXT, G1Model, Wire, control_body, prefix
from sqlalchemy.ext.asyncio import create_async_engine
from starlette.staticfiles import StaticFiles
from test_auth_postgres import LOGIN
from test_m3_1_native_context_postgres import reconcile_body
from test_m3_1_provenance_postgres import raw
from test_m6_agent_intents_postgres import FLOWER
from test_m6_owner_decisions_postgres import owner_get
from test_tenancy_postgres import A

NEW_FACT = "Размер 45 mm. Клиент подтвердил новый размер. Подтверждение мастера G1-R2."
OLD_QUESTION = "Подскажите, какой референс лучше приложить к описанию?"
OLD_REPLY = "Можно приложить референс к описанию."
MANUAL = "Как мастер подтверждаю: используем размер 45 mm."
FRESH_FACTS = "Подтверждаю новую заявку: flower forearm 45 mm linework."
FRESH_QUESTION = "Какой размер мы в итоге согласовали с мастером?"
NEW_REPLY = "С мастером согласован размер 45 mm."


def report(stage, **facts):
    print(
        "G1R4", json.dumps({"stage": stage, **facts}, default=str, ensure_ascii=False), flush=True
    )


class R4Wire(Wire):
    def __init__(self):
        super().__init__()
        self.acknowledged = []

    async def request(self, request):
        result = await super().request(request)
        if request.url.path.endswith("/sendMessage") and result.is_success:
            response = result.json()
            if response["ok"]:
                self.acknowledged.append(response["result"])
        return result


class R4Model(G1Model):
    def __init__(self, route, wire):
        super().__init__(route, wire)
        self.calls_entered = 0

    async def complete(self, request):
        self.calls_entered += 1
        context = [json.loads(m.text) for m in request.request.messages if m.role == "context"]
        intake = next(c for c in context if c.get("revision") == "conversation_intake_v1")
        [source] = intake["sources"]
        latest = source["text"]
        if latest == TEXT:
            return await super().complete(request)

        assert latest in {OLD_QUESTION, FRESH_FACTS, FRESH_QUESTION}
        confirmed = next(c for c in context if c.get("revision") == "conversation_context_v1")
        current = next(
            json.loads(m.text)["current"] for m in request.request.messages if m.role == "user"
        )
        assert any(row["text"] == latest and row["origin"] == "CLIENT_INBOUND" for row in current)
        resumed = latest != OLD_QUESTION
        active_text = confirmed["owner_confirmed_text"]
        assert active_text == (NEW_FACT if resumed else OLD_FACT), (
            "Unexpected active Native Context"
        )
        size = active_text.split(".")[0].removeprefix("Размер ")
        authors = {}
        if resumed:
            for content, author in ((CLARIFICATION, "CLIENT_INBOUND"), (MANUAL, "OWNER_MANUAL")):
                [row] = [row for row in confirmed["recent"] if row["text"] == content]
                assert row["source"] == "RECENT_HISTORY" and row["origin"] == author
                assert row["delivery_status"] == ("SENT" if author == "OWNER_MANUAL" else None)
                authors[author] = {"delivery": row["delivery_status"], "history": row["source"]}
            assert size == "45 mm" and "G1-R1" not in active_text

        if latest == FRESH_FACTS:
            assert any("prepare_service_request" in c.get("available_intents", ()) for c in context)
            self.values = FLOWER | {"approximate_size": size}
            response = await self.prepare_request(request)
            [intent] = self.answer.intents
            assert intent.name == "prepare_service_request"
            assert intent.source.model_dump(mode="json") == {
                key: source[key] for key in ("message_id", "source_version")
            }
            selected = intent.name
        else:
            reply = f"С мастером согласован размер {size}." if resumed else OLD_REPLY
            payload = {
                "kind": "reply",
                "text": reply,
                "reason": None,
                "intake": {
                    "service_id": None,
                    "category": "FAQ_ONLY",
                    "switch_request": False,
                    "facts": [],
                },
            }
            self.requests.append(request)
            self.answer = validate_conversation_result(request.config, payload)
            response = AdapterResponse(
                kind="OUTPUT", output_json=json.dumps(payload, ensure_ascii=False)
            )
            selected = "reply"

        observed = {
            "message": source["message_id"],
            "source_version": source["source_version"],
            "context": "G1-R2" if resumed else "G1-R1",
            "effective_size": size,
            "authors": authors,
            "result": selected,
        }
        self.seen.append(observed)
        report("model_boundary", **observed)
        return response


async def post(owner, token, path, body, *, key=None):
    key = key or str(uuid4())
    response = await owner.client.post(path, headers=token | {"Idempotency-Key": key}, json=body)
    return {
        "path": path,
        "status": response.status_code,
        "key": key,
        "command": body,
        "body": response.json(),
    }


def accepted(command, operation, status=200):
    body = command["body"]
    report(
        "owner_command",
        operation=operation,
        http=command["status"],
        outcome=body.get("outcome"),
        error=body.get("error", {}).get("code"),
    )
    assert command["status"] == status and command["key"]
    assert body["outcome"] == "ACCEPTED"
    return body.get("result", body)


@asynccontextmanager
async def open_case(h, auth, monkeypatch, *, reply_profile):
    wire = R4Wire()
    commands = []
    model = None

    def adapter(route):
        nonlocal model
        if model is None:
            model = R4Model(route, wire)
        return model

    async def initial_resume(owner, token, cid):
        url = prefix(cid)
        before = await owner_get(owner, url + "/human-context")
        assert before["control_mode"] == "HUMAN" and before["policy"] == "ON"
        command = await post(
            owner,
            token,
            url + "/human-context/reconcile",
            reconcile_body(before, value=OLD_FACT),
        )
        initial = accepted(command, "initial_reconcile")
        commands.append(command)
        saved = await owner_get(owner, url + "/human-context")
        assert saved["control_mode"] == "HUMAN"
        assert saved["current_revision"]["text"] == OLD_FACT
        assert saved["current_revision"]["revision_id"] == initial["revision_id"]
        command = await post(owner, token, url + "/resume", control_body(saved))
        resumed = accepted(command, "initial_resume")
        assert resumed["accepted_mode"] == "AI"
        commands.append(command)
        report("initial_resume", revision=initial["revision_id"], **resumed)
        return resumed

    monkeypatch.setattr(m11_1b_fixtures, "Wire", lambda: wire)
    monkeypatch.setattr(m11_1b_fixtures, "resume", initial_resume)
    monkeypatch.setattr(m11_a1, "A1Model", adapter)
    if reply_profile:
        # Telegram v9 commits only its typed operations. Ordinary replies use
        # the same v7 EVAL_ONLY admission as the reference A1 control.
        async def runtime(
            h, cid, tg, embeddings, files, checkout, _, vision, stack, reconciliation
        ):
            return await m11_a1.runtime(
                h, cid, tg, embeddings, files, checkout, True, vision, stack, reconciliation
            )

        monkeypatch.setattr(m11_1b_fixtures, "runtime", runtime)
    async with journey(h, auth, monkeypatch, terms("NONE", fixed_price(400_000)), paid=False) as s:
        ingress = s.send
        events = [raw(value="Здравствуйте!")]

        async def send(value):
            await ingress(value)
            events.append(value)

        s.send = send
        yield s, commands, events, ingress


def new_worker(h, s, original, stack):
    pool = create_async_engine(
        h.runtime.engine.url,
        hide_parameters=True,
        connect_args={"application_name": "c8-g1-r4-restart"},
    )
    stack.push_async_callback(pool.dispose)
    database = MessagingDatabase(pool, environment="TEST")
    model = R4Model(original.ai.settings.config.route, s.wire)
    configured = create_worker(
        database,
        h.adapter,
        environment="TEST",
        intake_settings=original.ai.settings,
        model=lambda: model,
        ai_telegram=original.telegram,
        ai_embeddings=s.embeddings.client,
        portfolio_storage=h.store,
        ai_vision=original.ai.database.turn_vision.client,
    )
    stack.push_async_callback(configured.ai.database.turn_vision.close)
    stack.push_async_callback(configured.portfolio_delivery.close)
    files = FetchTransfer(
        h.files, database, ChannelImageProvider(h.provider, original.telegram), h.store
    )
    stack.push_async_callback(files.close)
    return Worker(
        database,
        h.adapter,
        files=files,
        telegram=original.telegram,
        ai=configured.ai,
        portfolio_delivery=configured.portfolio_delivery,
    ), model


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
                str(frontend / "e2e/m11-3a-g1-r4.mjs"),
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
