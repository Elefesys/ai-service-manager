"""Synthetic Telegram acceptance boundary and the two real consoles for G2."""

import asyncio
import json
import re
import socket
from contextlib import asynccontextmanager, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import uvicorn
from asm.messaging.database import worker_active
from m11_3a_g1_r4_fixtures import OLD_REPLY, R4Wire
from sqlalchemy import event as sql_event
from starlette.responses import FileResponse
from starlette.staticfiles import StaticFiles
from test_auth_postgres import LOGIN
from test_m2_3_db_postgres import EXTERNAL
from test_tenancy_postgres import A


def report(stage, **facts):
    print("G2", json.dumps({"stage": stage, **facts}, default=str, ensure_ascii=False), flush=True)


class InflightWire(R4Wire):
    def __init__(self):
        super().__init__()
        self.chat = None
        self.posts = []
        self.effects = []
        self.accepted = asyncio.Event()
        self.release = asyncio.Event()
        self.lost = []
        self.cancelled = 0

    async def request(self, request):
        if not request.url.path.endswith("/sendMessage"):
            return await super().request(request)
        self.calls.append("sendMessage")
        self.posts.append(request.method)
        assert not worker_active()
        assert request.method == "POST" and self.chat
        assert json.loads(request.content) == {
            "business_connection_id": EXTERNAL,
            "chat_id": self.chat,
            "text": OLD_REPLY,
        }
        self.effects.append(datetime.now(UTC))
        self.accepted.set()
        try:
            await self.release.wait()
        except asyncio.CancelledError:
            self.cancelled += 1
            raise
        self.lost.append(datetime.now(UTC))
        raise httpx.ReadTimeout("Response lost after synthetic acceptance", request=request)


@contextmanager
def observe_delivery(worker, trace):
    """Record production SQL calls without changing parameters, results or transactions."""

    def observe(_connection, _cursor, statement, params, _context, _many):
        if statement.startswith("SELECT platform.ai_delivery_begin("):
            trace["begin"].append(params["job"])
        elif statement.startswith("SELECT platform.messaging_finish_send("):
            trace["finish"].append(
                {key: params[key] for key in ("job", "attempt", "outcome", "provider_id", "error")}
            )

    engine = worker.database._engine.sync_engine
    sql_event.listen(engine, "before_cursor_execute", observe)
    try:
        yield
    finally:
        sql_event.remove(engine, "before_cursor_execute", observe)


@asynccontextmanager
async def consoles(s, auth, operator):
    frontend = Path(__file__).resolve().parents[1] / "frontend"
    shell = frontend / "dist/index.html"
    assert shell.is_file(), "Build the checked-out frontend first"

    # Serve the production SPA entry at both console URLs on the local stand.
    s.app.add_route("/ops/", lambda _request: FileResponse(shell))
    s.app.mount("/", StaticFiles(directory=frontend / "dist", html=True))
    origin = auth.settings.auth_origins[0]
    owner_password = auth.password.get_secret_value()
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
                str(frontend / "e2e/m11-3b-g2.mjs"),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            errors = asyncio.create_task(process.stderr.read())

            async def check(phase, **data):
                process.stdin.write(
                    (json.dumps({"phase": phase, **data}, default=str) + "\n").encode()
                )
                await process.stdin.drain()
                async with asyncio.timeout(45):
                    while True:
                        line = await process.stdout.readline()
                        if not line:
                            reason = (await errors).decode(errors="replace")
                            for secret in (owner_password, operator.password):
                                reason = reason.replace(secret, "[redacted]")
                            raise AssertionError(re.sub(r"https?://[^\s'\"<>]+", "[url]", reason))
                        row = json.loads(line)
                        if "result" in row:
                            return row["result"]
                        report("chromium", **row)

            try:
                assert (
                    await check(
                        "start",
                        origin=origin,
                        workspace=A,
                        conversation=s.cid,
                        owner={"login": LOGIN, "password": owner_password},
                        operator={"login": operator.login, "password": operator.password},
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
