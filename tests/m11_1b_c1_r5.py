"""M11.1B-R5 C1 from the original photo to the master's delivered reply."""

import asyncio
import hashlib
import json
import re
import socket
from contextlib import AsyncExitStack
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import m11_1b_fixtures
import m11_a1
import pytest
import uvicorn
from asm.files.config import StorageSettings
from asm.files.database import FileDatabase
from asm.files.models import ReadManifest
from asm.files.provider import ChannelImageProvider
from asm.files.storage import S3ObjectStorage
from asm.files.transfer import FetchTransfer
from asm.foundation import create_worker
from asm.messaging.worker import Worker
from m8_payment_obligation_fixtures import terms
from m11_1b_c1 import (
    CAPTION,
    KNOWLEDGE,
    OBSERVATION,
    CoverUpModel,
    CoverUpWire,
    configure,
    drain,
    vision_response,
)
from m11_1b_fixtures import journey, record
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
from m11_a1_fixtures import counts, reply
from starlette.staticfiles import StaticFiles
from test_auth_postgres import LOGIN
from test_m2_1_postgres import query
from test_m6_owner_decisions_postgres import owner_get
from test_m6_pricing_postgres import MANUAL
from test_m6_service_requests_api_postgres import route
from test_m9_owner_decision_wait_postgres import restarted
from test_tenancy_postgres import BA, A

pytestmark = pytest.mark.integration
CLARIFICATION = "Какого размера старая татуировка в сантиметрах?"
INTERNAL_NOTE = "Внутренняя заметка мастера C8. Оценка после уточнения размера."


class ReplyWire(CoverUpWire):
    def __init__(self):
        super().__init__()
        self.accepted = []

    async def request(self, request):
        response = await super().request(request)
        if request.url.path.endswith("/sendMessage") and response.is_success:
            value = response.json()
            if value.get("ok") is True:
                self.accepted.append(value["result"])
        return response


async def serve_test_photo(h, session, origin, pin, result):
    """Serve the bytes stored by the inbound worker at URLs issued by the TEST signer."""
    reads = []
    grants = {}

    async def get_photo(reader, writer):
        try:
            request = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=6)
            method, target, _ = request.split(b"\r\n", 1)[0].split(b" ")
            grant = grants.pop(target, None)
            if method != b"GET" or grant is None or grant[1] <= datetime.now(UTC):
                writer.write(
                    b"HTTP/1.1 403 Forbidden\r\nConnection: close\r\nContent-Length: 0\r\n\r\n"
                )
            else:
                data, mime = h.store.values[grant[0]]
                digest = hashlib.sha256(data).hexdigest()
                assert digest == pin["source_sha256"]
                headers = (
                    f"HTTP/1.1 200 OK\r\nContent-Type: {mime}\r\nCache-Control: no-store\r\n"
                    f"Access-Control-Allow-Origin: {origin}\r\n"
                    f"Content-Length: {len(data)}\r\nConnection: close\r\n\r\n"
                )
                writer.write(headers.encode() + data)
                reads.append(digest)
            await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()

    endpoint = await session.stack.enter_async_context(
        await asyncio.start_server(get_photo, "127.0.0.1", 0)
    )
    url = f"http://127.0.0.1:{endpoint.sockets[0].getsockname()[1]}"
    signer = S3ObjectStorage(StorageSettings(endpoint=url, presign_endpoint=url))
    session.stack.push_async_callback(signer.close)

    def sign_read(manifest):
        assert isinstance(manifest, ReadManifest)
        assert manifest.workspace_id == A and manifest.conversation_id == session.cid
        assert manifest.message_id == result["message"] and manifest.file_id == result["file"]
        assert manifest.manifest.sha256 == pin["source_sha256"]
        grant = signer.presign_get(manifest)
        if not grant.url.startswith(url + "/"):
            raise AssertionError("Expected the local test storage origin")
        grants[grant.url[len(url) :].encode("ascii")] = manifest.storage_key, grant.expires_at
        return grant

    h.store.presign_get = sign_read
    return reads


async def inspect_console(app, auth, evidence, checkpoints):
    frontend = Path(__file__).resolve().parents[1] / "frontend"
    assert (frontend / "dist" / "index.html").is_file(), "Build the checked-out frontend first"
    app.mount("/", StaticFiles(directory=frontend / "dist", html=True))
    origin = auth.settings.auth_origins[0]
    password = auth.password.get_secret_value()
    payload = json.dumps(evidence | {"origin": origin, "login": LOGIN, "password": password})
    server = uvicorn.Server(uvicorn.Config(app, lifespan="off", log_config=None, access_log=False))
    rows = []
    stages = iter(checkpoints)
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
                str(frontend / "e2e" / "m11-1b-c1-r5.mjs"),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            errors = asyncio.create_task(process.stderr.read())
            try:
                async with asyncio.timeout(110):
                    process.stdin.write(payload.encode() + b"\n")
                    await process.stdin.drain()
                    while line := await process.stdout.readline():
                        row = json.loads(line)
                        record("c1_r5_chromium", **row)
                        if "checkpoint" in row:
                            name = row["checkpoint"]
                            assert name == next(stages, None), row
                            await checkpoints[name](row, rows)
                            process.stdin.write(b"{}\n")
                            await process.stdin.drain()
                        else:
                            rows.append(row)
                    await process.wait()
                    stderr = await errors
            finally:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
                await errors
                process.stdin.close()
        finally:
            server.should_exit = True
            await serving
    error = stderr.decode(errors="replace").replace(password, "[redacted]")
    assert process.returncode == 0, re.sub(r"https?://[^\s'\"<>]+", "[url]", error)
    assert next(stages, None) is None
    for phase in ("delivered", "after_send", "after_delivery_reload", "after_replay"):
        assert {(row["width"], row["height"]) for row in rows if row["phase"] == phase} == {
            (1280, 720),
            (393, 727),
        }


async def read_effects(h):
    [total] = await query(
        h,
        """SELECT (SELECT count(*) FROM app.escalations WHERE workspace_id=:w) AS tasks,
                  (SELECT count(*) FROM app.messages WHERE workspace_id=:w AND direction='OUTBOUND') AS outbound,
                  (SELECT count(*) FROM app.outbox_events WHERE workspace_id=:w) AS outbox""",
        w=A,
    )
    domain_counts = await counts(h)
    for key in (
        "clients",
        "conversations",
        "messages",
        "file_objects",
        "vision_analyses",
        "ai_runs",
    ):
        del domain_counts[key]
    return dict(total) | domain_counts


async def manual_messages(h):
    return await query(
        h,
        """SELECT m.id AS message_id,m.conversation_id,c.client_id,m.connection_id,
                  m.provider_chat_id,m.text,o.id AS outbox_id,o.kind,o.status AS outbox_status,
                  o.provider_message_id,j.id AS send_job_id,j.status AS send_status,
                  j.attempt_count,j.error_code
             FROM app.messages m JOIN app.conversations c
               ON (c.workspace_id,c.id)=(m.workspace_id,m.conversation_id)
             JOIN app.outbox_events o ON (o.workspace_id,o.message_id)=(m.workspace_id,m.id)
             JOIN platform.messaging_jobs j ON (j.workspace_id,j.outbox_id)=(o.workspace_id,o.id)
            WHERE m.workspace_id=:w AND m.direction='OUTBOUND'""",
        w=A,
    )


async def task_timers(h, task):
    return await query(
        h,
        """SELECT id,step,status,attempt_count,escalation_outcome FROM platform.messaging_jobs
           WHERE (workspace_id,escalation_id)=(:w,:e) AND kind='ESCALATION_TIMER' ORDER BY step""",
        w=A,
        e=task,
    )


async def restart_and_drain(h, session, worker, wire):
    async with restarted(h.adapter) as fresh, AsyncExitStack() as cleanup:
        model = CoverUpModel(worker.ai.settings.config.route, wire.processing)
        runtime = create_worker(
            fresh.database,
            h.adapter,
            environment="TEST",
            intake_settings=worker.ai.settings,
            model=lambda: model,
            ai_telegram=worker.telegram,
            ai_embeddings=session.embeddings.client,
            portfolio_storage=h.store,
            ai_vision=worker.ai.database.turn_vision.client,
        )
        files = FetchTransfer(
            FileDatabase(fresh.database),
            fresh.database,
            ChannelImageProvider(h.provider, worker.telegram),
            h.store,
        )
        cleanup.push_async_callback(files.close)
        cleanup.push_async_callback(runtime.ai.database.turn_vision.close)
        cleanup.push_async_callback(runtime.portfolio_delivery.close)
        new_worker = Worker(
            fresh.database,
            h.adapter,
            telegram=worker.telegram,
            ai=runtime.ai,
            portfolio_delivery=runtime.portfolio_delivery,
            files=files,
            fiscal_receipts=True,
        )
        assert new_worker.worker_id != worker.worker_id
        jobs = await drain(h, new_worker)
        assert not model.requests
        return jobs, new_worker.worker_id


async def test_m11_1b_c1_r5_cover_up_owner_context(scheduling_pg, auth, monkeypatch):
    h = scheduling_pg
    wire = ReplyWire()
    monkeypatch.setattr(
        m11_a1, "A1Model", lambda model_route: CoverUpModel(model_route, wire.processing)
    )
    monkeypatch.setattr(m11_a1, "body", vision_response)
    monkeypatch.setattr(m11_a1, "observation", lambda: OBSERVATION)
    monkeypatch.setattr(m11_1b_fixtures, "Wire", lambda: wire)
    monkeypatch.setattr(m11_1b_fixtures, "setup", configure)

    async with journey(h, auth, monkeypatch, terms("NONE", MANUAL), paid=False) as session:
        before = await read_effects(h)
        assert not any(before.values())
        record("c1_r5_before_photo", counts=await counts(h), effects=before, sends=len(wire.sent))
        start = await session.start()
        worker, model = start()
        event = reply(100002, 502, CAPTION)
        inbound = event["business_message"]
        del inbound["text"]
        inbound.update(
            caption=CAPTION, photo=[{"file_id": m11_a1.PHOTO, "width": 64, "height": 96}]
        )
        await session.send(event)
        jobs = await drain(h, worker)
        chain_sql = """SELECT u.id AS telegram_receipt,i.id AS inbox,i.status AS inbox_status,
                      m.id AS message,m.version AS message_version,m.provider_message_id,
                      f.id AS file,f.version AS file_version,r.id AS ai_run,r.job_id,r.client_id,
                      r.conversation_id,r.connection_id,r.turn_id,r.resume_receipt_id,r.control_generation,
                      r.media_pin,r.search_pin,r.result,d.selected_kind,d.escalation_id,
                      d.message_id AS outbound,d.outbox_id,d.send_job_id
                 FROM platform.telegram_update_receipts u JOIN platform.inbox_events i
                   ON (i.workspace_id,i.id)=(u.workspace_id,u.inbox_id)
                 JOIN app.messages m ON (m.workspace_id,m.id)=(i.workspace_id,i.message_id)
                 JOIN app.file_objects f ON (f.workspace_id,f.message_id)=(m.workspace_id,m.id)
                 JOIN platform.ai_runs r ON (r.workspace_id,r.conversation_id)=(m.workspace_id,m.conversation_id)
                 JOIN platform.ai_deliveries d ON (d.workspace_id,d.job_id)=(r.workspace_id,r.job_id)
                WHERE u.workspace_id=:w AND u.update_id=:update"""
        update = str(event["update_id"])
        [result] = await query(h, chain_sql, w=A, update=update)
        [generation] = [job for job in jobs if job["id"] == result["job_id"]]
        assert generation["status"] == "SUCCEEDED" and generation["step"] == "AI_GENERATE", jobs
        assert all(job["status"] != "DEAD" for job in jobs), jobs
        assert len(model.requests) == 1 and wire.processing == ["VISION", "MODEL"]
        assert result["inbox_status"] == "PROCESSED" and result["provider_message_id"] == "502"
        assert str(result["resume_receipt_id"]) == session.resumed["receipt_id"]
        assert str(result["control_generation"]) == session.resumed["accepted_generation"]
        pin = result["media_pin"]
        for field in ("client_id", "conversation_id", "file_version", "message_version"):
            assert pin[field] == str(result[field])
        assert pin["file_id"] == str(result["file"]) and pin["message_id"] == str(result["message"])
        assert pin["client_id"] == session.resumed["client_id"]
        assert pin["conversation_id"] == str(session.cid)
        assert pin["source_sha256"] == hashlib.sha256(wire.photo).hexdigest()
        api = f"/api/v1/workspaces/{A}"
        media = await owner_get(
            session.owner, f"{api}/businesses/{BA}/portfolio/conversations/{session.cid}"
        )
        assert media["media_pin"] == pin
        await m11_a1.verify_analysis(h, wire, media, pin)

        [call] = model.requests
        context = {
            value["revision"]: value
            for msg in call.request.messages
            if msg.role == "context"
            if (value := json.loads(msg.text)).get("revision")
        }
        [caption] = context["conversation_intake_v1"]["sources"]
        assert (caption["text"], caption["message_id"]) == (CAPTION, pin["message_id"])
        knowledge = context["business_knowledge_v3"]
        [fragment] = knowledge["search"]["fragments"]
        assert (fragment["revision_id"], fragment["text"]) == (
            session.published["source"],
            KNOWLEDGE,
        )
        assert knowledge["analysis"]["analysis_id"] == pin["analysis_id"]

        assert result["selected_kind"] == result["result"]["kind"] == "handoff"
        assert (
            result["result"]["intake"]["category"] == "COVER_UP"
            and result["result"]["text"] is None
        )
        assert result["outbound"] is result["outbox_id"] is result["send_job_id"] is None
        path = f"{api}/escalations"
        card = await owner_get(session.owner, f"{path}/{result['escalation_id']}")
        queue = await owner_get(session.owner, path + "?status=PENDING")
        assert [item["escalation_id"] for item in queue["items"]] == [card["escalation_id"]]
        for field in ("escalation_id", "client_id", "conversation_id", "turn_id"):
            assert card[field] == str(result[field])
        assert (card["status"], card["validity"], card["reason"]) == (
            "PENDING",
            "CURRENT",
            "OWNER_DECISION_REQUIRED",
        )
        assert card["can_resolve"] and card["summary_current"]
        summary = card["summary"]
        assert (summary["category"], summary["status"]) == ("COVER_UP", "OWNER_HANDOFF")
        [fact] = summary["facts"]
        assert (fact["value"], fact["source"]["message_id"], fact["source"]["source_version"]) == (
            "розой",
            pin["message_id"],
            caption["source_version"],
        )

        history = await owner_get(session.owner, f"{api}/conversations/{session.cid}/messages")
        [source] = [row for row in history["items"] if row["message_id"] == pin["message_id"]]
        assert source["current"]["text"] == CAPTION and source["file"]["status"] == "READY"
        assert len(history["items"]) == 2 and all(
            row["direction"] == "INBOUND" for row in history["items"]
        )
        assert await owner_get(session.owner, route(session.cid)) is None
        effects = await read_effects(h)
        assert effects == before | {"tasks": 1}
        assert not session.shop.requests and not wire.sent
        timers = [job for job in jobs if job["kind"] == "ESCALATION_TIMER"]
        assert {job["step"] for job in timers} == {"REMIND_1", "REMIND_2", "EXPIRE"}
        assert all(
            job["status"] == "READY"
            and job["future"]
            and job["escalation_id"] == result["escalation_id"]
            for job in timers
        )
        record(
            "c1_r5_owner_api",
            chain=dict(result),
            card=card,
            source_version=caption["source_version"],
            original=source["current"],
            knowledge_chunk=fragment["chunk_id"],
            processing=wire.processing,
            telegram_calls=wire.calls,
            sends=len(wire.sent),
            effects=effects,
            timers=timers,
        )
        # A separate new customer over the same controlled Telegram connection.
        other = reply(100003, 503, "Мой вопрос из второй переписки")
        different = event["business_message"]["from"]["id"] + 20000
        other["business_message"]["chat"]["id"] = different
        other["business_message"]["from"]["id"] = different
        await session.send(other)
        extra = await drain(h, session.delivery_worker())
        assert not [j for j in extra if j["status"] == "DEAD"]
        [second] = await query(
            h,
            "SELECT id, client_id FROM app.conversations WHERE workspace_id=:w AND id<>:c",
            w=A,
            c=session.cid,
        )
        assert second["client_id"] != result["client_id"]
        assert not wire.sent and not session.shop.requests
        assert await read_effects(h) == effects

        reads = await serve_test_photo(h, session, auth.settings.auth_origins[0], pin, result)
        task = result["escalation_id"]
        path_task = f"{path}/{task}"
        control_path = f"{api}/conversations/{session.cid}/control"
        other_messages = f"{api}/conversations/{second['id']}/messages"
        [other_message] = (await owner_get(session.owner, other_messages))["items"]
        chat_id = str(inbound["chat"]["id"])
        connection = inbound["business_connection_id"]
        reply_effects = effects | {"outbound": 1, "outbox": 1}
        finished_jobs = None

        async def before_reply(_, rows):
            assert reads == [pin["source_sha256"]] * 4
            assert {(row["width"], row["height"], row["phase"]) for row in rows} == {
                (width, height, phase)
                for width, height in ((1280, 720), (393, 727))
                for phase in ("initial", "reload")
            }
            assert len(rows) == 4 and all(
                row["returned"] and row["draft_preserved"] for row in rows
            )
            assert await read_effects(h) == effects
            assert not wire.sent and not session.shop.requests
            current = await owner_get(session.owner, path_task)
            fields = ("escalation_id", "status", "version", "maintenance", "reminders")
            assert all(current[field] == card[field] for field in fields)
            assert current["current_context"]["control_mode"] == "AI"
            final_timers = await task_timers(h, task)
            assert {(row["id"], row["step"], row["status"]) for row in final_timers} == {
                (job["id"], job["step"], job["status"]) for job in timers
            }
            record(
                "c1_r5_before_reply",
                reads=len(reads),
                digest=pin["source_sha256"],
                task=task,
                timers=[dict(row) for row in final_timers],
                effects=effects,
                second_client=second["client_id"],
                second_conversation=second["id"],
                second_message=other_message["message_id"],
                second_chat=different,
            )

        async def internal(row, _):
            current = await owner_get(session.owner, path_task)
            assert row["status"] == current["status"] == "RESOLVED"
            assert (
                current["version"] == "2" and current["resolution"]["answer_text"] == INTERNAL_NOTE
            )
            assert not wire.sent and not wire.accepted
            assert await read_effects(h) == effects
            record(
                "c1_r5_internal",
                task=task,
                receipt=row["receipt"],
                status=current["status"],
                outbox=0,
                sends=0,
            )

        async def takeover(row, _):
            control = await owner_get(session.owner, control_path)
            assert row["mode"] == control["control_mode"] == "HUMAN"
            assert control["client_id"] == card["client_id"]
            assert await read_effects(h) == effects and not wire.sent
            record(
                "c1_r5_takeover",
                receipt=row["receipt"],
                client=control["client_id"],
                mode=control["control_mode"],
                generation=control["control_generation"],
                sends=0,
            )

        async def enqueued(row, _):
            nonlocal finished_jobs
            assert await read_effects(h) == reply_effects
            [queued] = await manual_messages(h)
            assert (str(queued["message_id"]), queued["conversation_id"], queued["client_id"]) == (
                row["message"],
                session.cid,
                result["client_id"],
            )
            assert queued["connection_id"] == result["connection_id"]
            assert (queued["provider_chat_id"], queued["text"]) == (chat_id, CLARIFICATION)
            assert (queued["kind"], queued["outbox_status"], queued["send_status"]) == (
                "SEND_MANUAL_TEXT",
                "PENDING",
                "READY",
            )
            assert queued["provider_message_id"] is None and queued["attempt_count"] == 0
            assert not wire.sent and not wire.accepted
            record("c1_r5_enqueued", receipt=row["receipt"], **dict(queued), telegram_accepts=0)

            finished_jobs = await drain(h, worker)
            [message] = await manual_messages(h)
            [submitted], [accepted] = wire.sent, wire.accepted
            assert submitted == {
                "business_connection_id": connection,
                "chat_id": chat_id,
                "text": CLARIFICATION,
            }
            assert accepted["chat"]["id"] == int(chat_id) != different
            assert accepted["business_connection_id"] == connection
            for field in ("message_id", "conversation_id", "client_id", "outbox_id", "send_job_id"):
                assert message[field] == queued[field]
            assert (message["outbox_status"], message["send_status"], message["attempt_count"]) == (
                "SENT",
                "SUCCEEDED",
                1,
            )
            assert message["provider_message_id"] == str(accepted["message_id"])
            assert message["error_code"] is None and not [
                job for job in finished_jobs if job["status"] == "DEAD"
            ]
            assert await read_effects(h) == reply_effects and not session.shop.requests
            [outbound] = [
                item
                for item in (
                    await owner_get(session.owner, f"{api}/conversations/{session.cid}/messages")
                )["items"]
                if item["direction"] == "OUTBOUND"
            ]
            assert (
                outbound["message_id"],
                outbound["current"]["text"],
                outbound["delivery"]["status"],
            ) == (row["message"], CLARIFICATION, "SENT")
            assert (await owner_get(session.owner, other_messages))["items"] == [other_message]
            record(
                "c1_r5_delivered",
                **dict(message),
                external_connection=connection,
                telegram_accepts=len(wire.accepted),
                second_outbound=0,
            )

        async def replay(_, _rows):
            delivered = await manual_messages(h)
            task_before = await owner_get(session.owner, path_task)
            scheduled = await task_timers(h, task)
            totals = await counts(h)
            calls = list(wire.calls)
            embeddings = len(session.embeddings.requests)
            assert task_before["status"] == "RESOLVED" and task_before["version"] == "2"
            assert (await owner_get(session.owner, path + "?status=PENDING"))["items"] == []
            assert await owner_get(session.owner, route(session.cid)) is None
            await session.send(event)
            after_jobs, new_worker = await restart_and_drain(h, session, worker, wire)
            assert after_jobs == finished_jobs
            assert await query(h, chain_sql, w=A, update=update) == [result]
            assert await counts(h) == totals and await read_effects(h) == reply_effects
            assert await manual_messages(h) == delivered
            assert await task_timers(h, task) == scheduled
            current = await owner_get(session.owner, path_task)
            assert {k: v for k, v in current.items() if k != "observed_at"} == {
                k: v for k, v in task_before.items() if k != "observed_at"
            }
            pending = await owner_get(session.owner, path + "?status=PENDING")
            resolved = await owner_get(session.owner, path + "?status=RESOLVED")
            assert not pending["items"] and [
                item["escalation_id"] for item in resolved["items"]
            ] == [str(task)]
            assert (await owner_get(session.owner, other_messages))["items"] == [other_message]
            assert (
                not session.shop.requests
                and await owner_get(session.owner, route(session.cid)) is None
            )
            assert len(wire.sent) == len(wire.accepted) == 1 and wire.calls == calls
            assert wire.vision_calls == len(model.requests) == 1 and wire.processing == [
                "VISION",
                "MODEL",
            ]
            assert len(session.embeddings.requests) == embeddings
            record(
                "c1_r5_replay",
                update=update,
                inbox=result["inbox"],
                message=result["message"],
                file=result["file"],
                run=result["ai_run"],
                task=task,
                task_status=current["status"],
                maintenance=current["maintenance"],
                reminders=current["reminders"],
                timers=[dict(item) for item in scheduled],
                pending=0,
                resolved=1,
                worker_before=worker.worker_id,
                worker_after=new_worker,
                outgoing=dict(delivered[0]),
                vision=wire.vision_calls,
                model=len(model.requests),
                embeddings_before=embeddings,
                embeddings_after=len(session.embeddings.requests),
                telegram_accepts=1,
                second_outbound=0,
                effects=reply_effects,
            )

        await inspect_console(
            session.app,
            auth,
            {
                "workspace": str(A),
                "business": str(BA),
                "task": card["escalation_id"],
                "second": str(second["id"]),
                "second_client": str(second["client_id"]),
                "file": str(result["file"]),
                "client": card["client_id"],
                "conversation": card["conversation_id"],
                "message": pin["message_id"],
                "question": card["question"],
                "caption": CAPTION,
                "note": INTERNAL_NOTE,
                "reply": CLARIFICATION,
            },
            {
                "before_reply": before_reply,
                "internal": internal,
                "takeover": takeover,
                "enqueued": enqueued,
                "replay": replay,
            },
        )
