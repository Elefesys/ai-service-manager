"""Synthetic boundaries and PostgreSQL lock observation for D1."""

import asyncio
import base64
import hashlib
import json
import os
import re
import socket
from contextlib import AsyncExitStack
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import uvicorn
from asm.ai.vision import pixels
from asm.files.validation import decode_image
from asm.foundation import create_worker
from asm.messaging.database import MessagingDatabase
from asm.messaging.worker import Worker
from asm.telegram.provisioning import ProvisionRequest, commit_binding
from m5_knowledge_search_fixtures import WireBytes, wire_response
from m11_a1 import PHOTO, A1Model
from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import create_async_engine
from starlette.staticfiles import StaticFiles
from test_auth_postgres import LOGIN
from test_m2_1_postgres import query
from test_m2_3_db_postgres import BOT, EXTERNAL, OWNER, observed
from test_m3_1_native_context_postgres import policy
from test_m3_1_provenance_postgres import raw
from test_m5_vision_pixels import body, source
from test_m9_appointment_reminder_postgres import TelegramWire
from test_tenancy_postgres import BA, A

SECOND_EXTERNAL = "d1-second-test-route"
SECOND_PHOTO = "d1-second-photo"
PHOTO_SIZES = {PHOTO: (64, 96), SECOND_PHOTO: (80, 96)}


def record(stage, **fields):
    print("D1", json.dumps({"stage": stage, **fields}, default=str, ensure_ascii=False), flush=True)


class Wire(TelegramWire):
    def __init__(self):
        super().__init__()
        self.connections.add(SECOND_EXTERNAL)
        self.photos = {
            name: source(size=size, metadata=False) for name, size in PHOTO_SIZES.items()
        }
        self.derivatives = {
            name: pixels(photo, decode_image(photo)).content for name, photo in self.photos.items()
        }
        self.calls = []
        self.accepted = []
        self.trace = []
        self.second_probe = None

    async def request(self, request):
        method = request.url.path.rsplit("/", 1)[-1]
        self.calls.append(method)
        if method == "getFile":
            name = json.loads(request.content)["file_id"]
            assert name in self.photos
            return httpx.Response(
                200,
                json={"ok": True, "result": {"file_id": name, "file_path": f"photos/{name}.png"}},
            )
        if method.endswith(".png"):
            assert request.method == "GET"
            return httpx.Response(200, stream=WireBytes(self.photos[method.removesuffix(".png")]))
        response = await super().request(request)
        if method == "getBusinessConnection" and self.second_probe is not None:
            if json.loads(request.content)["business_connection_id"] == SECOND_EXTERNAL:
                arrived, go = self.second_probe
                arrived.set()
                await go.wait()
        if method == "sendMessage" and response.is_success and response.json()["ok"]:
            self.accepted.append((json.loads(request.content), response.json()["result"]))
        return response

    async def vision(self, request):
        image = json.loads(request.content)["messages"][1]["content"][1]["image_url"]["url"]
        assert image.startswith("data:image/png;base64,")
        png = base64.b64decode(image.partition(",")[2], validate=True)
        [name] = [name for name, derivative in self.derivatives.items() if derivative == png]
        self.trace.append(("VISION", name))
        return wire_response(body())


class Model(A1Model):
    def __init__(self, route, trace):
        super().__init__(route)
        self.trace = trace

    async def complete(self, request):
        self.trace.append(("MODEL", request.config.prompt_revision))
        return await super().complete(request)


def inbound(update, provider_message, caption, *, chat, external=EXTERNAL, photo=None):
    event = raw(update, provider_message, value=caption, chat=chat, sender=chat, photo=photo)
    message = event["business_message"]
    message.update(date=int(datetime.now(UTC).timestamp()), business_connection_id=external)
    if photo is not None:
        width, height = PHOTO_SIZES[photo]
        message["photo"][0].update(width=width, height=height)
    return event


async def provision_second_route(h):
    [billing] = await query(
        h,
        """SELECT a.contact_display_name,s.effective_from,s.effective_until
           FROM platform.workspace_billing_accounts a JOIN platform.workspace_subscriptions s
             USING(workspace_id) WHERE a.workspace_id=:w""",
        w=A,
    )
    request = ProvisionRequest("TEST", A, BA, OWNER, **dict(billing))
    binding = await commit_binding(
        request,
        os.environ["ASM_MIGRATION_DATABASE_URL"],
        BOT,
        observed(external_connection_id=SECOND_EXTERNAL),
    )
    assert binding.binding_outcome == "CREATED" and binding.billing_outcome == "NOOP"
    # Match the access setup of the first TEST route before receiving any client data.
    async with h.migrator.begin() as connection:
        result = await connection.execute(
            text("""UPDATE platform.telegram_connection_state SET material_enabled=true
                    WHERE workspace_id=:w AND connection_id=:c"""),
            {"w": A, "c": binding.connection_id},
        )
        assert result.rowcount == 1
    native = await policy(h, binding.connection_id)
    record("test_route", connection=binding.connection_id, owner=OWNER, business=BA, policy=native)
    return binding.connection_id


async def ready_choices(h, gateway, workers):
    """Deliver regular claims to their separately admitted synthetic workers."""
    async with asyncio.timeout(15):
        while True:
            rows = await query(
                h,
                """SELECT id,connection_id FROM platform.messaging_jobs
                   WHERE workspace_id=:w AND step='AI_GENERATE' AND status='READY'""",
                w=A,
            )
            if len(rows) == len(workers):
                assert {row["connection_id"] for row in rows} == set(workers)
                return {row["id"] for row in rows}
            claim = await gateway.claim_job("d1-webhook-worker")
            if claim is None:
                await asyncio.sleep(0.05)
            else:
                await workers[claim.connection_id].execute(claim)


def start_worker(h, journey, original, stack, name, *, barrier=None, stages=None):
    engine = create_async_engine(
        os.environ["ASM_DATABASE_URL"],
        hide_parameters=True,
        connect_args={"application_name": name},
    )
    stack.push_async_callback(engine.dispose)
    if stages is not None:

        @event.listens_for(engine.sync_engine, "before_cursor_execute")
        def capture_stage(_connection, _cursor, statement, params, _context, _many):
            if "SELECT platform.scheduling_intent_command(" in statement:
                stages[name] = {key: params[key] for key in ("stage", "job", "run")}

    database = MessagingDatabase(engine, barrier=barrier, environment="TEST")
    model = Model(original.ai.settings.config.route, journey.wire.trace)
    runtime = create_worker(
        database,
        h.adapter,
        environment="TEST",
        intake_settings=original.ai.settings,
        model=lambda: model,
        ai_telegram=original.telegram,
        ai_embeddings=journey.embeddings.client,
        portfolio_storage=h.store,
        ai_vision=original.ai.database.turn_vision.client,
    )
    stack.push_async_callback(runtime.ai.database.turn_vision.close)
    stack.push_async_callback(runtime.portfolio_delivery.close)
    return Worker(
        database,
        h.adapter,
        telegram=original.telegram,
        ai=runtime.ai,
        portfolio_delivery=runtime.portfolio_delivery,
        fiscal_receipts=True,
    ), model


async def booking_wait(observer):
    sql = text("""WITH gate AS (
            SELECT hashtextextended(:business_scope || '|CONFIGURATION_V1', 2018) AS key
        )
        SELECT hold.pid AS holder_pid, wait.pid AS waiter_pid,
          hold.backend_xid::text AS holder_xid, wait.backend_xid::text AS waiter_xid,
          hold.state AS holder_state, wait.state AS waiter_state,
          hold.xact_start AS holder_started_at, wait.xact_start AS waiter_started_at,
          wait.wait_event_type, wait.wait_event, pg_blocking_pids(wait.pid) AS blockers,
          position('SELECT platform.scheduling_intent_command(' IN wait.query)>0 AS booking_command,
          pending.classid::bigint AS classid,pending.objid::bigint AS objid,pending.objsubid,
          owned.mode AS holder_lock,pending.mode AS waiter_lock,
          clock_timestamp() AS observed_at
        FROM pg_stat_activity hold CROSS JOIN pg_stat_activity wait
        CROSS JOIN gate
        JOIN pg_locks pending ON pending.pid=wait.pid AND pending.locktype='advisory' AND NOT pending.granted
        JOIN pg_locks owned ON owned.pid=hold.pid AND owned.locktype='advisory' AND owned.granted
          AND (owned.database,owned.classid,owned.objid,owned.objsubid)=
                (pending.database,pending.classid,pending.objid,pending.objsubid)
        WHERE pending.classid::bigint=((gate.key >> 32) & 4294967295)
          AND pending.objid::bigint=(gate.key & 4294967295) AND pending.objsubid=1
          AND hold.application_name='d1-select-a' AND wait.application_name='d1-select-b'
          AND wait.wait_event_type='Lock' AND hold.pid=ANY(pg_blocking_pids(wait.pid))
          AND hold.datname=current_database() AND wait.datname=hold.datname""")
    async with asyncio.timeout(5):
        while True:
            rows = (await observer.execute(sql, {"business_scope": f"{A}:{BA}"})).mappings().all()
            if rows:
                [evidence] = rows
                return dict(evidence)
            await asyncio.sleep(0.01)


async def compete(h, journey, originals, ready):
    paused = asyncio.Event()
    release = asyncio.Event()
    second_prepared = asyncio.Event()
    second_go = asyncio.Event()
    stages = {}

    async def before_commit(point):
        if point == "scheduling_intent_before_commit":
            paused.set()
            await release.wait()

    claims = {}
    for _ in originals:
        claim = await h.kernel.claim_job("d1-ai-dispatch", ai=True)
        assert claim is not None and claim.job_id in ready
        claims[claim.connection_id] = claim
    assert claims.keys() == originals.keys()
    a_connection, b_connection = originals

    async with AsyncExitStack() as stack:
        a, a_model = start_worker(
            h,
            journey,
            originals[a_connection],
            stack,
            "d1-select-a",
            barrier=before_commit,
            stages=stages,
        )
        b, b_model = start_worker(
            h, journey, originals[b_connection], stack, "d1-select-b", stages=stages
        )
        observer = await stack.enter_async_context(h.runtime.engine.connect())
        await observer.execution_options(isolation_level="AUTOCOMMIT")
        # B finishes its model call before A takes the booking locks. Delay only
        # the handoff of B's genuine simulated rights response to the command.
        journey.wire.second_probe = second_prepared, second_go
        tasks = [asyncio.create_task(b.execute(claims[b_connection]))]
        try:
            await asyncio.wait_for(second_prepared.wait(), 12)
            tasks.append(asyncio.create_task(a.execute(claims[a_connection])))
            await asyncio.wait_for(paused.wait(), 12)
            second_go.set()
            evidence = await booking_wait(observer)
            assert evidence["booking_command"] and evidence["wait_event"] == "advisory"
            assert (evidence["holder_lock"], evidence["waiter_lock"]) == (
                "ExclusiveLock",
                "ExclusiveLock",
            )
            assert evidence["holder_pid"] != evidence["waiter_pid"]
            assert evidence["holder_xid"] and evidence["waiter_xid"]
            assert evidence["holder_xid"] != evidence["waiter_xid"]
            assert (evidence["holder_state"], evidence["waiter_state"]) == (
                "idle in transaction",
                "active",
            )
            assert stages["d1-select-a"]["stage"] == "FINISH"
            assert stages["d1-select-b"]["stage"] == "OBSERVE"
            commands = {key: dict(value) for key, value in stages.items()}
            record(
                "overlap",
                **evidence,
                holder=commands["d1-select-a"],
                waiter=commands["d1-select-b"],
                holder_worker=a.worker_id,
                waiter_worker=b.worker_id,
            )
            release.set()
            await asyncio.wait_for(asyncio.gather(*tasks), 12)
            assert len(a_model.requests) == len(b_model.requests) == 1
            captured = {}
            for label, xid, outcome in (
                ("d1-select-a", "holder_xid", "CONFIRMED"),
                ("d1-select-b", "waiter_xid", "OPTION_UNAVAILABLE"),
            ):
                [receipt] = await query(
                    h,
                    """SELECT a.run_id,a.transaction_id::text AS xid,a.option_id,
                       a.source_message_id,a.outbox_id,a.phase,a.result->>'outcome' AS outcome,
                       j.id AS job,j.status,j.attempt_count,c.recorded_at,f.expires_at
                    FROM platform.scheduling_turn_actions a
                    JOIN platform.ai_runs r ON (r.workspace_id,r.id)=(a.workspace_id,a.run_id)
                    JOIN platform.messaging_jobs j ON (j.workspace_id,j.id)=(r.workspace_id,r.job_id)
                    JOIN app.availability_options o ON (o.workspace_id,o.business_id,o.id)=(a.workspace_id,a.business_id,a.option_id)
                    JOIN app.availability_offers f ON (f.workspace_id,f.business_id,f.id)=(o.workspace_id,o.business_id,o.offer_id)
                    JOIN platform.scheduling_command_receipts c ON (c.workspace_id,c.business_id,c.subject_id,c.command_key)=
                       (f.workspace_id,f.business_id,f.session_id,'m7-chat:'||o.id::text) AND c.subject_kind='CLIENT'
                    WHERE (a.workspace_id,a.run_id)=(:w,:run)""",
                    w=A,
                    run=commands[label]["run"],
                )
                assert (
                    receipt["xid"],
                    receipt["phase"],
                    receipt["outcome"],
                    receipt["status"],
                    receipt["attempt_count"],
                ) == (
                    evidence[xid],
                    "DONE",
                    outcome,
                    "SUCCEEDED",
                    1,
                )
                assert receipt["recorded_at"] < receipt["expires_at"]
                captured[label] = dict(receipt)
            record("race_committed", **captured)
        finally:
            release.set()
            second_go.set()
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            journey.wire.second_probe = None
    return evidence


async def browser(app, auth, evidence):
    frontend = Path(__file__).resolve().parents[1] / "frontend"
    assert (frontend / "dist/index.html").is_file(), "Build the checked-out frontend first"
    app.mount("/", StaticFiles(directory=frontend / "dist", html=True))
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
            process = await asyncio.create_subprocess_exec(
                "node",
                str(frontend / "e2e/m11-2a-d1.mjs"),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                async with asyncio.timeout(90):
                    stdout, stderr = await process.communicate(payload.encode())
            finally:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
        finally:
            server.should_exit = True
            await serving
    for line in stdout.splitlines():
        record("chromium", **json.loads(line))
    output = stderr.decode(errors="replace").replace(password, "[redacted]")
    assert process.returncode == 0, re.sub(r"https?://[^\s'\"<>]+", "[url]", output)
    return [json.loads(line) for line in stdout.splitlines()]


def digest(image):
    return hashlib.sha256(image).hexdigest()
