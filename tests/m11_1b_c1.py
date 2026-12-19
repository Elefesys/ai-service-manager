"""M11.1B C1 on a disposable synthetic TEST database. Run this file explicitly."""

import asyncio
import hashlib
import json
import os
import socket
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

import m11_1b_fixtures
import m11_a1
import pytest
import uvicorn
from asm.ai.contracts import validate_conversation_result
from m5_knowledge_search_fixtures import owner_unit, publication
from m7_scheduling_fixtures import POLICY
from m8_payment_obligation_fixtures import terms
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
from PIL import Image, ImageDraw
from starlette.staticfiles import StaticFiles
from test_auth_postgres import LOGIN
from test_m2_1_postgres import query
from test_m5_intake_postgres import Extractor
from test_m5_vision_pixels import body as vision_body
from test_m6_owner_decisions_postgres import owner_get
from test_m6_pricing_postgres import MANUAL
from test_m6_service_requests_api_postgres import route
from test_tenancy_postgres import BA, A

pytestmark = pytest.mark.integration

CAPTION = "Можно перекрыть её розой? Сколько будет стоить и когда можно записаться?"
KNOWLEDGE = "Для оценки перекрытия мастер смотрит старую татуировку и уточняет её размеры."
OBSERVATION = {
    "revision": "vision_result_v1",
    "subject": "Бледный тёмный рисунок на фоне оттенка кожи",
    "styles": ["Контур"],
    "details": ["Пересекающиеся линии и окружность"],
    "uncertainty": ["По фото без масштаба размер не определяется"],
    "scale": "UNKNOWN",
}


class CoverUpWire(m11_a1.Wire):
    def __init__(self):
        super().__init__()
        image = Image.new("RGB", (64, 96), (214, 174, 148))
        draw = ImageDraw.Draw(image)
        ink = (90, 83, 91)
        draw.ellipse((18, 30, 47, 59), outline=ink, width=2)
        draw.line([(19, 51), (32, 34), (46, 52), (19, 51)], fill=ink, width=2)
        stream = BytesIO()
        image.save(stream, format="PNG")
        self.photo = stream.getvalue()
        self.processing = []

    async def vision(self, request):
        response = await super().vision(request)
        self.processing.append("VISION")
        return response


class CoverUpModel(Extractor):
    def __init__(self, model_route, processing):
        super().__init__(model_route, {"idea": "розой"}, category="COVER_UP")
        self.processing = processing

    async def complete(self, request):
        self.processing.append("MODEL")
        # The adapter returns a reply candidate and the extracted category. The
        # application's intake projection must choose and commit the handoff.
        response = await super().complete(request)
        self.candidate = validate_conversation_result(
            request.config, json.loads(response.output_json)
        )
        return response


def vision_response():
    response = vision_body()
    response["choices"][0]["message"]["content"] = json.dumps(OBSERVATION, ensure_ascii=False)
    return response


async def configure(h, embeddings, bundle, *, paid):
    assert not paid
    receipt, state, _ = await publication(h, [KNOWLEDGE], embeddings, bundle=bundle)
    async with owner_unit(h) as owner:
        schedule = await owner.scheduling_owner_read(BA, "consultation", None)
        await owner.scheduling_owner_command(
            BA,
            "consultation",
            "schedule",
            {
                "expected_version": schedule["schedule_version"],
                "timezone": "Asia/Novosibirsk",
                "week": [
                    {"weekday": day, "start_minute": 600, "end_minute": 1080} for day in range(7)
                ],
            },
        )
        schedule = await owner.scheduling_owner_read(BA, "consultation", None)
        await owner.scheduling_owner_command(
            BA,
            "consultation",
            "policy",
            {
                **{key: value for key, value in POLICY.items() if key != "action"},
                "expected_version": schedule["schedule_version"],
            },
        )
    result = {
        "activation": state["activation_version"],
        "source": state["sources"][0]["head"]["revision_id"],
        "build": state["builds"][0]["build_id"],
        "release": receipt["result"]["release_id"],
    }
    record("c1_configuration", business=BA, price=bundle["services"][0]["price"], **result)
    return result


async def drain(h, worker):
    async with asyncio.timeout(25):
        while True:
            work = await worker.run_once()
            if worker.ai is not None:
                work = await worker.run_once(ai_only=True) or work
            if work:
                continue
            jobs = await query(
                h,
                """
                SELECT id,kind,step,status,error_code,turn_outcome,attempt_count,escalation_id,
                       available_at > clock_timestamp() AS future
                FROM platform.messaging_jobs WHERE workspace_id=:w ORDER BY created_at,id
                """,
                w=A,
            )
            if all(
                row["status"] in {"SUCCEEDED", "DEAD"}
                or (
                    row["kind"] == "ESCALATION_TIMER" and row["status"] == "READY" and row["future"]
                )
                for row in jobs
            ):
                return [dict(row) for row in jobs]
            await asyncio.sleep(0.1)


async def commercial_counts(h):
    totals = await counts(h)
    return {
        key: totals[key]
        for key in (
            "quotes",
            "quote_acceptances",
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
    }


async def show_missing_task(app, auth, evidence):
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
                str(frontend / "e2e" / "m11-1b-c1.mjs"),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env={key: value for key, value in os.environ.items() if key != "LD_PRELOAD"},
            )
            try:
                stdout, stderr = await asyncio.wait_for(process.communicate(payload.encode()), 90)
            finally:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
            for line in stdout.decode().splitlines():
                record("c1_chromium", **json.loads(line))
            assert process.returncode == 0, stderr.decode(errors="replace").replace(
                password, "[redacted]"
            )
        finally:
            server.should_exit = True
            await serving


async def test_m11_1b_c1_cover_up_handoff(scheduling_pg, auth, monkeypatch):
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
        before = await counts(h)
        assert before["messages"] == 1 and not wire.sent
        assert all(before[key] == 0 for key in ("file_objects", "vision_analyses", "ai_runs"))
        record("c1_before_photo", counts=before, sends=len(wire.sent))
        start = await session.start()
        worker, model = start()
        photo = reply(100002, 502, CAPTION)
        incoming = photo["business_message"]
        del incoming["text"]
        incoming.update(
            caption=CAPTION, photo=[{"file_id": m11_a1.PHOTO, "width": 64, "height": 96}]
        )
        await session.send(photo)
        jobs = await drain(h, worker)
        runs = await query(
            h,
            """
            SELECT id,job_id,turn_id,client_id,conversation_id,media_pin,search_pin,resume_receipt_id,
                   control_generation,result FROM platform.ai_runs
            WHERE (workspace_id,conversation_id)=(:w,:c)
            """,
            w=A,
            c=session.cid,
        )
        deliveries = await query(
            h,
            """
            SELECT run_id,turn_id,selected_kind,escalation_id,message_id,outbox_id,send_job_id
            FROM platform.ai_deliveries WHERE workspace_id=:w
            """,
            w=A,
        )
        inbound = await query(
            h,
            """
            SELECT u.id AS telegram_receipt,i.id AS inbox,i.status,i.result_code,m.id AS message,
                   m.version,m.provider_message_id,m.image_file_id AS telegram_file,m.conversation_id,
                   f.id AS file,f.version AS file_version
            FROM platform.telegram_update_receipts u JOIN platform.inbox_events i
                 ON (i.workspace_id,i.id)=(u.workspace_id,u.inbox_id)
              LEFT JOIN app.messages m ON (m.workspace_id,m.id)=(i.workspace_id,i.message_id)
              LEFT JOIN app.file_objects f ON (f.workspace_id,f.message_id)=(m.workspace_id,m.id)
            WHERE u.workspace_id=:w AND u.update_id=:update
            """,
            w=A,
            update=str(photo["update_id"]),
        )
        record(
            "c1_pipeline",
            inbound=[dict(row) for row in inbound],
            jobs=jobs,
            runs=[dict(row) for row in runs],
            deliveries=[dict(row) for row in deliveries],
            processing=wire.processing,
            telegram_calls=wire.calls,
            sent_texts=[msg["text"] for msg in wire.sent],
            commercial=await commercial_counts(h),
        )
        [source], [run] = inbound, runs
        assert source["status"] == source["result_code"] == "PROCESSED"
        assert len(model.requests) == 1 and wire.processing == ["VISION", "MODEL"]
        assert str(run["resume_receipt_id"]) == session.resumed["receipt_id"]
        assert str(run["control_generation"]) == session.resumed["accepted_generation"]
        assert str(run["client_id"]) == session.resumed["client_id"]
        pin = run["media_pin"]
        assert (
            pin["conversation_id"]
            == str(run["conversation_id"])
            == str(source["conversation_id"])
            == str(session.cid)
        )
        assert pin["client_id"] == str(run["client_id"])
        assert pin["message_id"] == str(source["message"]) and pin["message_version"] == str(
            source["version"]
        )
        assert pin["file_id"] == str(source["file"])
        assert pin["file_version"] == str(source["file_version"])
        assert source["telegram_file"] == m11_a1.PHOTO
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
        assert model.candidate.kind == "reply" and model.candidate.intake.category == "COVER_UP"
        [idea] = model.candidate.intake.facts
        assert idea.source.message_id == caption["message_id"]
        assert idea.source.source_version == caption["source_version"]
        record(
            "c1_input",
            source=caption,
            media=pin,
            analysis=media["vision_analysis"],
            chunk=fragment["chunk_id"],
            candidate_kind=model.candidate.kind,
            category=model.candidate.intake.category,
            analysis_before_model=True,
        )

        listed = await owner_get(session.owner, f"{api}/escalations")
        original = await owner_get(session.owner, f"{api}/conversations/{session.cid}/messages")
        projection = await owner_get(
            session.owner, f"{api}/businesses/{BA}/intake/conversations/{session.cid}"
        )
        request = await owner_get(session.owner, route(session.cid))
        [persisted] = await query(
            h,
            """
            SELECT (SELECT count(*) FROM app.escalations WHERE workspace_id=:w) AS escalations,
                   (SELECT count(*) FROM platform.intake_escalation_links WHERE workspace_id=:w) AS intake_links,
                   (SELECT count(*) FROM app.outbox_events WHERE workspace_id=:w) AS outbox
            """,
            w=A,
        )
        [message] = [row for row in original["items"] if row["message_id"] == pin["message_id"]]
        assert message["current"]["text"] == CAPTION and message["file"]["status"] == "READY"
        if not listed["items"]:
            record(
                "c1_owner_task_absent",
                projection_status=projection["status"],
                projection_category=projection["category"],
                projection_version=projection["version"],
                owner_pending=0,
                request=request,
                **dict(persisted),
            )
            await show_missing_task(
                session.app,
                auth,
                {
                    "workspace": str(A),
                    "business": str(BA),
                    "conversation": str(session.cid),
                    "client": str(run["client_id"]),
                    "message": pin["message_id"],
                    "caption": CAPTION,
                },
            )

        [generation] = [job for job in jobs if job["id"] == run["job_id"]]
        assert generation["status"] == "SUCCEEDED", (
            "C1: a valid COVER_UP classification must commit a handoff and produce an owner task. "
            f"AI_GENERATE {generation['id']} ended {generation['status']}/{generation['error_code']}; "
            f"AIRun {run['id']} has result {run['result']!r}; owner_pending={len(listed['items'])}."
        )
        assert not [job for job in jobs if job["status"] == "DEAD"], jobs
        assert (
            run["result"]["kind"] == "handoff" and run["result"]["intake"]["category"] == "COVER_UP"
        )
        [handoff] = [row for row in deliveries if row["run_id"] == run["id"]]
        assert handoff["selected_kind"] == "handoff" and handoff["escalation_id"] is not None
        task_url = f"{api}/escalations/{handoff['escalation_id']}"
        card = await owner_get(session.owner, task_url)
        record(
            "c1_owner_task",
            card=card,
            listed=[item["escalation_id"] for item in listed["items"]],
            messages=[
                {
                    "message": row["message_id"],
                    "direction": row["direction"],
                    "text": row["current"]["text"],
                }
                for row in original["items"]
            ],
        )
        assert [item["escalation_id"] for item in listed["items"]] == [card["escalation_id"]]
        assert (
            card["escalation_id"],
            card["client_id"],
            card["conversation_id"],
            card["turn_id"],
        ) == tuple(
            str(value)
            for value in (handoff["escalation_id"], run["client_id"], session.cid, run["turn_id"])
        )
        assert card["status"] == "PENDING" and card["can_resolve"]
        assert card["policy"] == "PRELIMINARY_INTAKE_OWNER_V1" and card["summary_current"]
        assert (
            card["summary"]["category"] == "COVER_UP"
            and card["summary"]["status"] == "OWNER_HANDOFF"
        )
        [fact] = card["summary"]["facts"]
        assert (fact["value"], fact["source"]["message_id"], fact["source"]["source_version"]) == (
            "розой",
            pin["message_id"],
            caption["source_version"],
        )
        assert request is None
        assert not any((await commercial_counts(h)).values())
        assert not session.shop.requests
