"""M11.1B-R5 C1. Open the source photo from a second conversation without sending."""

import asyncio
import hashlib
import json
import re
import socket
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import m11_1b_fixtures
import m11_a1
import pytest
import uvicorn
from asm.files.config import StorageSettings
from asm.files.models import ReadManifest
from asm.files.storage import S3ObjectStorage
from m8_payment_obligation_fixtures import terms
from m11_1b_c1 import (
    CAPTION,
    KNOWLEDGE,
    OBSERVATION,
    CoverUpModel,
    CoverUpWire,
    commercial_counts,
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
from test_tenancy_postgres import BA, A

pytestmark = pytest.mark.integration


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


async def inspect_console(app, auth, evidence):
    frontend = Path(__file__).resolve().parents[1] / "frontend"
    assert (frontend / "dist" / "index.html").is_file(), "Build the checked-out frontend first"
    app.mount("/", StaticFiles(directory=frontend / "dist", html=True))
    origin = auth.settings.auth_origins[0]
    password = auth.password.get_secret_value()
    payload = json.dumps(evidence | {"origin": origin, "login": LOGIN, "password": password})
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
                str(frontend / "e2e" / "m11-1b-c1-r5.mjs"),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                stdout, stderr = await asyncio.wait_for(process.communicate(payload.encode()), 90)
            finally:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
        finally:
            server.should_exit = True
            await serving
    rows = [json.loads(line) for line in stdout.splitlines()]
    for row in rows:
        record("c1_r5_chromium", **row)
    error = stderr.decode(errors="replace").replace(password, "[redacted]")
    assert process.returncode == 0, re.sub(r"https?://[^\s'\"<>]+", "[url]", error)
    assert {(row["width"], row["height"], row["phase"]) for row in rows} == {
        (width, height, phase)
        for width, height in ((1280, 720), (393, 727))
        for phase in ("initial", "reload")
    }
    return rows


async def read_effects(h):
    [total] = await query(
        h,
        """SELECT (SELECT count(*) FROM app.escalations WHERE workspace_id=:w) AS tasks,
                  (SELECT count(*) FROM app.messages WHERE workspace_id=:w AND direction='OUTBOUND') AS outbound,
                  (SELECT count(*) FROM app.outbox_events WHERE workspace_id=:w) AS outbox""",
        w=A,
    )
    return dict(total) | await commercial_counts(h)


async def test_m11_1b_c1_r5_cover_up_owner_context(scheduling_pg, auth, monkeypatch):
    h = scheduling_pg
    wire = CoverUpWire()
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
        [result] = await query(
            h,
            """SELECT u.id AS telegram_receipt,i.id AS inbox,i.status AS inbox_status,
                      m.id AS message,m.version AS message_version,m.provider_message_id,
                      f.id AS file,f.version AS file_version,r.id AS ai_run,r.job_id,r.client_id,
                      r.conversation_id,r.turn_id,r.resume_receipt_id,r.control_generation,
                      r.media_pin,r.search_pin,r.result,d.selected_kind,d.escalation_id,
                      d.message_id AS outbound,d.outbox_id,d.send_job_id
                 FROM platform.telegram_update_receipts u JOIN platform.inbox_events i
                   ON (i.workspace_id,i.id)=(u.workspace_id,u.inbox_id)
                 JOIN app.messages m ON (m.workspace_id,m.id)=(i.workspace_id,i.message_id)
                 JOIN app.file_objects f ON (f.workspace_id,f.message_id)=(m.workspace_id,m.id)
                 JOIN platform.ai_runs r ON (r.workspace_id,r.conversation_id)=(m.workspace_id,m.conversation_id)
                 JOIN platform.ai_deliveries d ON (d.workspace_id,d.job_id)=(r.workspace_id,r.job_id)
                WHERE u.workspace_id=:w AND u.update_id=:update""",
            w=A,
            update=str(event["update_id"]),
        )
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
        rows = await inspect_console(
            session.app,
            auth,
            {
                "workspace": str(A),
                "business": str(BA),
                "task": card["escalation_id"],
                "second": str(second["id"]),
                "file": str(result["file"]),
                "client": card["client_id"],
                "conversation": card["conversation_id"],
                "message": pin["message_id"],
                "question": card["question"],
                "caption": CAPTION,
            },
        )
        assert reads == [pin["source_sha256"]] * 4
        assert len(rows) == 4 and all(row["returned"] and row["draft_preserved"] for row in rows)
        assert await read_effects(h) == effects
        assert not wire.sent and not session.shop.requests
        current = await owner_get(session.owner, f"{path}/{result['escalation_id']}")
        unchanged_fields = ("escalation_id", "status", "version", "maintenance", "reminders")
        assert all(current[field] == card[field] for field in unchanged_fields)
        final_timers = await query(
            h,
            """SELECT id,step,status FROM platform.messaging_jobs
               WHERE (workspace_id,escalation_id)=(:w,:e) AND kind='ESCALATION_TIMER'""",
            w=A,
            e=result["escalation_id"],
        )
        assert {(row["id"], row["step"], row["status"]) for row in final_timers} == {
            (job["id"], job["step"], job["status"]) for job in timers
        }
        assert current["current_context"]["control_mode"] == "AI"
        record(
            "c1_r5_stop",
            reads=len(reads),
            digest=pin["source_sha256"],
            **{field: current[field] for field in unchanged_fields},
            timers=[dict(row) for row in final_timers],
            effects=effects,
            sends=len(wire.sent),
        )
