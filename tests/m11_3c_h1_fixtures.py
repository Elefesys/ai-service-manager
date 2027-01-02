"""Read-only observations, Telegram accounting and the real H1 consoles."""

import asyncio
import json
import re
import socket
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn
from asm.files.provider import ChannelImageProvider
from asm.files.transfer import FetchTransfer
from asm.foundation import create_worker
from asm.messaging.database import MessagingDatabase, worker_active
from asm.messaging.worker import Worker
from m9_client_question_followup_fixtures import FOLLOWUP, PROMPT
from m11_a1 import Wire
from sqlalchemy import event as sql_event
from sqlalchemy.ext.asyncio import create_async_engine
from starlette.responses import FileResponse
from starlette.staticfiles import StaticFiles
from test_auth_postgres import LOGIN
from test_m3_1_native_context_postgres import scalar
from test_m7_scheduling_intents_postgres import SchedulingFake
from test_tenancy_postgres import A


def report(case, stage, **facts):
    print(
        "H1",
        json.dumps({"case": case, "stage": stage, **facts}, default=str, ensure_ascii=False),
        flush=True,
    )


class H1Wire(Wire):
    def __init__(self):
        super().__init__()
        self.posts = []
        self.effects = []

    async def request(self, request):
        if not request.url.path.endswith("/sendMessage"):
            return await super().request(request)
        assert not worker_active() and request.method == "POST"
        body = json.loads(request.content)
        posted_at = datetime.now(UTC)
        self.posts.append((posted_at, body))
        response = await super().request(request)
        if response.status_code == 200 and response.json()["ok"] is True:
            accepted = response.json()["result"]
            self.effects.append((posted_at, body, str(accepted["message_id"])))
        return response


def delivery_totals(wire):
    def kind(body):
        if body["text"] == PROMPT:
            return "question"
        if body["text"] == FOLLOWUP:
            return "followup"
        if "Свободные варианты:" in body["text"]:
            return "options"
        return "quote"

    return {
        name: {
            "posts": sum(kind(body) == name for _, body in wire.posts),
            "effects": sum(kind(body) == name for _, body, _ in wire.effects),
        }
        for name in ("quote", "question", "followup", "options")
    }


async def wait_due(h, deadline):
    now = await scalar(h, "SELECT clock_timestamp()")
    async with asyncio.timeout(max(0, (deadline - now).total_seconds()) + 6):
        while now < deadline:
            await asyncio.sleep(min(2, (deadline - now).total_seconds()))
            now = await scalar(h, "SELECT clock_timestamp()")
    return now


@contextmanager
def observe_timer(worker, history):
    def observe(_connection, _cursor, statement, params, _context, _many):
        for step in ("probe", "begin"):
            if statement.startswith(f"SELECT platform.client_question_{step}("):
                history.append((step, params["job"]))

    engine = worker.database._engine.sync_engine
    sql_event.listen(engine, "before_cursor_execute", observe)
    try:
        yield
    finally:
        sql_event.remove(engine, "before_cursor_execute", observe)


def timer_worker(h, original, stack, barrier):
    engine = create_async_engine(
        h.runtime.engine.url, hide_parameters=True, connect_args={"application_name": "c8-h1-timer"}
    )
    stack.push_async_callback(engine.dispose)
    database = MessagingDatabase(engine, barrier=barrier, environment="TEST")
    return Worker(database, h.adapter, telegram=original.telegram)


def restart_worker(h, s, original, stack):
    engine = create_async_engine(
        h.runtime.engine.url,
        hide_parameters=True,
        connect_args={"application_name": "c8-h1-restart"},
    )
    stack.push_async_callback(engine.dispose)
    database = MessagingDatabase(engine, environment="TEST")
    model = SchedulingFake(original.ai.settings.config.route)
    runtime = create_worker(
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
    stack.push_async_callback(runtime.ai.database.turn_vision.close)
    stack.push_async_callback(runtime.portfolio_delivery.close)
    files = FetchTransfer(
        h.files, database, ChannelImageProvider(h.provider, original.telegram), h.store
    )
    stack.push_async_callback(files.close)
    return Worker(
        database,
        h.adapter,
        files=files,
        telegram=original.telegram,
        ai=runtime.ai,
        portfolio_delivery=runtime.portfolio_delivery,
    ), model


async def chromium(s, auth, operator, case, evidence):
    frontend = Path(__file__).resolve().parents[1] / "frontend"
    shell = frontend / "dist/index.html"
    assert shell.is_file(), "Build the checked-out frontend first"
    s.app.add_route("/ops/", lambda _request: FileResponse(shell))
    s.app.mount("/", StaticFiles(directory=frontend / "dist", html=True))
    origin = auth.settings.auth_origins[0]
    password = auth.password.get_secret_value()
    payload = evidence | {
        "case": case,
        "origin": origin,
        "workspace": A,
        "conversation": s.cid,
        "owner": {"login": LOGIN, "password": password},
        "operator": {"login": operator.login, "password": operator.password},
    }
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
                str(frontend / "e2e/m11-3c-h1.mjs"),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                async with asyncio.timeout(80):
                    output, errors = await process.communicate(
                        json.dumps(payload, default=str).encode()
                    )
            finally:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
            diagnostic = errors.decode(errors="replace").replace(password, "[redacted]")
            diagnostic = re.sub(
                r"https?://[^\s'\"<>]+",
                "[url]",
                diagnostic.replace(operator.password, "[redacted]"),
            )
            assert process.returncode == 0, diagnostic
            observations = [json.loads(line) for line in output.splitlines()]
            assert len(observations) == 8
            assert {(r["cabinet"], r["width"], r["height"], r["reload"]) for r in observations} == {
                (cabinet, width, height, reload)
                for cabinet in ("OWNER", "OPS")
                for width, height in ((1280, 720), (393, 727))
                for reload in (False, True)
            }
            for row in observations:
                report(case, "chromium", **row)
        finally:
            server.should_exit = True
            await serving
