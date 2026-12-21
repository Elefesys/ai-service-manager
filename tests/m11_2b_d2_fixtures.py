"""D2 policy, conflict observation, and test-only transport orchestration."""

import asyncio
import json
import re
import socket
from contextlib import AsyncExitStack
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn
from asm.ai.contracts import SchedulingIntentGatewayConfig, validate_conversation_result
from asm.client_payments.checkout import Checkout
from asm.client_payments.reconciliation import PaymentReconciliation
from asm.messaging.database import MessagingDatabase
from asm.messaging.worker import Worker
from m5_knowledge_search_fixtures import owner_unit
from m7_scheduling_fixtures import POLICY
from m11_1b_fixtures import setup
from m11_2a_d1_fixtures import Model as D1Model
from m11_2a_d1_fixtures import booking_wait, start_worker
from m11_a1 import ZONE, runtime
from starlette.staticfiles import StaticFiles
from test_auth_postgres import LOGIN
from test_m2_1_postgres import query
from test_m3_1_native_context_postgres import scalar
from test_tenancy_postgres import BA, A

LIST_AFTER_1715 = "На завтра после обеда, но не раньше 17:15"


def record(stage, **fields):
    print("D2", json.dumps({"stage": stage, **fields}, default=str, ensure_ascii=False), flush=True)


class Model(D1Model):
    async def complete(self, request):
        if isinstance(request.config, SchedulingIntentGatewayConfig):
            intake = next(
                value
                for message in request.request.messages
                if message.role == "context"
                if (value := json.loads(message.text)).get("revision") == "conversation_intake_v1"
            )
            if intake["sources"][-1]["text"] == LIST_AFTER_1715:
                self.trace.append(("MODEL", request.config.prompt_revision))
                answer = await self.scheduling.complete(request)
                self.requests.append(request)
                self.answer = validate_conversation_result(
                    request.config, json.loads(answer.output_json)
                )
                return answer
        return await super().complete(request)


async def setup_d2(h, embeddings, bundle, *, paid):
    published = await setup(h, embeddings, bundle, paid=paid)
    async with owner_unit(h) as owner:
        before = await owner.scheduling_owner_read(BA, "consultation", None)
        await owner.scheduling_owner_command(
            BA,
            "consultation",
            "policy",
            {key: value for key, value in POLICY.items() if key != "action"}
            | {"expected_version": before["schedule_version"], "hold_ttl_minutes": 3},
        )
        current = await owner.scheduling_owner_read(BA, "consultation", None)
    [active] = await query(
        h,
        """
        SELECT p.id,p.resource_id,p.step_minutes,p.buffer_before_minutes,p.buffer_after_minutes,
               p.offer_ttl_minutes,p.hold_ttl_minutes
          FROM app.scheduling_policy_activations a JOIN app.scheduling_policy_revisions p
            ON (p.workspace_id,p.business_id,p.resource_id,p.service_id,p.id)=
               (a.workspace_id,a.business_id,a.resource_id,a.service_id,a.policy_id)
         WHERE (a.workspace_id,a.business_id,a.service_id)=(:w,:b,'consultation')""",
        w=A,
        b=BA,
    )
    assert tuple(
        active[k]
        for k in (
            "step_minutes",
            "buffer_before_minutes",
            "buffer_after_minutes",
            "offer_ttl_minutes",
            "hold_ttl_minutes",
        )
    ) == (15, 10, 5, 10, 3)
    record("policy", schedule_version=current["schedule_version"], **dict(active))
    return published | {"schedule_policy": dict(active)}


async def admit(h, journey, client, base):
    return await runtime(
        h,
        client.cid,
        base.telegram,
        journey.embeddings,
        base.files,
        base.checkout,
        False,
        base.ai.database.turn_vision.client,
        journey.stack,
        base.reconciliation,
    )


async def compete(h, journey, originals, ready):
    # Keep D1's real claim, database, and lock observation. A stages a paid hold.
    a_before_commit, commit_a, b_observed, continue_b = (asyncio.Event() for _ in range(4))
    stages = {}

    async def barrier(point):
        if point == "scheduling_intent_before_commit":
            a_before_commit.set()
            await commit_a.wait()

    claims = {}
    for _ in originals:
        claim = await h.kernel.claim_job("d2-ai-dispatch", ai=True)
        assert claim is not None and claim.job_id in ready
        claims[claim.connection_id] = claim
    assert claims.keys() == originals.keys()
    ca, cb = originals
    async with AsyncExitStack() as stack:
        a, am = start_worker(
            h, journey, originals[ca], stack, "d1-select-a", barrier=barrier, stages=stages
        )
        b, bm = start_worker(h, journey, originals[cb], stack, "d1-select-b", stages=stages)
        observer = await stack.enter_async_context(h.runtime.engine.connect())
        await observer.execution_options(isolation_level="AUTOCOMMIT")
        journey.wire.second_probe = b_observed, continue_b
        tasks = [asyncio.create_task(b.execute(claims[cb]))]
        try:
            await asyncio.wait_for(b_observed.wait(), 12)
            tasks.append(asyncio.create_task(a.execute(claims[ca])))
            await asyncio.wait_for(a_before_commit.wait(), 12)
            continue_b.set()
            evidence = await booking_wait(observer)
            assert evidence["holder_pid"] != evidence["waiter_pid"]
            assert evidence["holder_xid"] and evidence["waiter_xid"]
            assert evidence["holder_xid"] != evidence["waiter_xid"]
            assert evidence["booking_command"] and evidence["wait_event"] == "advisory"
            assert (evidence["holder_state"], evidence["waiter_state"]) == (
                "idle in transaction",
                "active",
            )
            sa, sb = stages["d1-select-a"], stages["d1-select-b"]
            assert (sa["stage"], sb["stage"]) == ("FINISH", "OBSERVE")
            assert (sa["job"], sb["job"]) == (claims[ca].job_id, claims[cb].job_id)
            record("overlap", **evidence, holder=sa, waiter=sb, workers=[a.worker_id, b.worker_id])
            commit_a.set()
            await asyncio.wait_for(asyncio.gather(*tasks), 12)
            assert len(am.requests) == len(bm.requests) == 1
            return (sa["run"], sb["run"]), evidence
        finally:
            commit_a.set()
            continue_b.set()
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            journey.wire.second_probe = None


async def selection_receipt(h, action):
    [receipt] = await query(
        h,
        """
        SELECT a.transaction_id::text AS xid,a.phase,a.option_id,a.source_message_id,
               j.id AS job,j.status,j.attempt_count,c.recorded_at,f.expires_at,f.id AS offer_id,
               a.result->>'outcome' AS outcome
          FROM platform.scheduling_turn_actions a
          JOIN platform.ai_runs r ON (r.workspace_id,r.id)=(a.workspace_id,a.run_id)
          JOIN platform.messaging_jobs j ON (j.workspace_id,j.id)=(r.workspace_id,r.job_id)
          JOIN app.availability_options o ON (o.workspace_id,o.business_id,o.id)=(a.workspace_id,a.business_id,a.option_id)
          JOIN app.availability_offers f ON (f.workspace_id,f.business_id,f.id)=(o.workspace_id,o.business_id,o.offer_id)
          JOIN platform.scheduling_command_receipts c ON (c.workspace_id,c.business_id,c.subject_id,c.command_key)=
            (f.workspace_id,f.business_id,f.session_id,'m7-chat:'||o.id::text) AND c.subject_kind='CLIENT'
         WHERE (a.workspace_id,a.run_id)=(:w,:r)""",
        w=A,
        r=action["run_id"],
    )
    assert (receipt["phase"], receipt["status"], receipt["attempt_count"]) == (
        "DONE",
        "SUCCEEDED",
        1,
    )
    assert receipt["recorded_at"] < receipt["expires_at"]
    record("select_receipt", run=action["run_id"], **dict(receipt))
    return receipt


def wall(instant):
    return datetime.fromisoformat(str(instant)).astimezone(ZONE).strftime("%H:%M")


async def wait_expiry(h, expires_at):
    before = await scalar(h, "SELECT clock_timestamp()")
    assert before < expires_at
    async with asyncio.timeout((expires_at - before).total_seconds() + 10):
        now = before
        while now < expires_at:
            await asyncio.sleep(min(2, (expires_at - now).total_seconds()))
            now = await scalar(h, "SELECT clock_timestamp()")
    record(
        "natural_expiry",
        before=before,
        expires_at=expires_at,
        observed_at=now,
        waited_seconds=(now - before).total_seconds(),
    )


def restart(h, journey, original, stack, name):
    ai, model = start_worker(h, journey, original, stack, name)
    # Reuse the already verified TEST shop configuration in the new worker.
    checkout = Checkout(ai.database, original.checkout.provider)
    checkout.shops.update(original.checkout.shops)
    reconciliation = PaymentReconciliation(
        ai.database, original.reconciliation.provider, original.reconciliation.shops
    )
    return Worker(
        ai.database,
        h.adapter,
        telegram=ai.telegram,
        ai=ai.ai,
        portfolio_delivery=ai.portfolio_delivery,
        checkout=checkout,
        reconciliation=reconciliation,
        fiscal_receipts=True,
    ), model


async def confirmation_context(h, conversation_id):
    [context] = await query(
        h,
        """
        WITH context AS MATERIALIZED (
            SELECT platform.human_context_projection(:w,:c,clock_timestamp()) AS value
        )
        SELECT value->>'policy' AS policy,value->>'coverage_status' AS coverage,
               value->'history_truncated' AS history_truncated,value->'context_blockers' AS blockers,
               value->'current_revision'->>'disposition' AS disposition,
               (SELECT count(*) FROM app.messages WHERE (workspace_id,conversation_id)=(:w,:c)) AS messages,
               (SELECT id FROM app.messages WHERE (workspace_id,conversation_id)=(:w,:c)
                 ORDER BY created_at DESC,id DESC LIMIT 1) AS latest_message
          FROM context""",
        w=A,
        c=conversation_id,
    )
    return dict(context)


def trace_paid_confirmation(h, journey, monkeypatch):
    probe_paid = MessagingDatabase.paid_hold_send_probe
    begin_paid = MessagingDatabase.begin_paid_hold_send

    async def probe(db, claim):
        [state] = await query(
            h,
            """
            SELECT clock_timestamp() AS db_now,j.id AS job,j.status AS job_status,b.status AS outbox_status,
                   b.attempt_id,b.message_id AS confirmation_message,r.appointment_id,r.hold_id,
                   p.status AS visit_status,p.visit_start,
                   l.kind AS allocation_kind,l.released_at,c.id AS conversation_id,c.client_id,c.provider_chat_id,
                   c.control_mode,c.control_generation,t.control_generation AS checkout_generation,
                   c.last_client_inbound_at,cn.status AS connection_status,cn.provider,
                   rights.generation AS rights_generation, rights.observation_version,
                   rights.observed_generation, rights.observed_at, rights.material_enabled, rights.can_reply,
                   rights.is_enabled,rights.error_code AS rights_error,
                   platform.human_context_admission(c.workspace_id,c.id,NULL) AS native_context,
                   platform.messaging_manual_send_allowed(c.workspace_id) AS billing_allows
              FROM platform.messaging_jobs j JOIN app.outbox_events b ON (b.workspace_id,b.id)=(j.workspace_id,j.outbox_id)
              JOIN platform.paid_hold_results r ON (r.workspace_id,r.outbox_id)=(b.workspace_id,b.id)
              JOIN app.payment_checkout_attempts t ON (t.workspace_id,t.id)=(r.workspace_id,r.attempt_id)
              JOIN app.conversations c ON (c.workspace_id,c.id)=(t.workspace_id,t.conversation_id)
              JOIN app.channel_connections cn ON (cn.workspace_id,cn.id)=(c.workspace_id,c.connection_id)
              JOIN platform.telegram_connection_state rights ON (rights.workspace_id,rights.connection_id)=(cn.workspace_id,cn.id)
              JOIN app.appointments p ON (p.workspace_id,p.id)=(r.workspace_id,r.appointment_id)
              JOIN app.resource_allocations l ON (l.workspace_id,l.id)=(p.workspace_id,p.allocation_id)
             WHERE (j.workspace_id,j.id)=(:w,:job)""",
            w=A,
            job=claim.job_id,
        )
        result = await probe_paid(db, claim)
        record(
            "confirmation_probe",
            **dict(state),
            context=await confirmation_context(h, state["conversation_id"]),
            probe=result is not None,
            probe_generation=result.generation if result else None,
            probe_version=result.observation_version if result else None,
            sends_before=len(journey.wire.sent),
        )
        return result

    async def begin(db, claim, receipt, observation):
        permit = await begin_paid(db, claim, receipt, observation)
        record(
            "confirmation_begin",
            job=claim.job_id,
            result=permit.code,
            observed=observation is not None,
            observation_error=observation.get("error_code") if observation else None,
            can_reply=observation.get("can_reply") if observation else None,
        )
        return permit

    monkeypatch.setattr(MessagingDatabase, "paid_hold_send_probe", probe)
    monkeypatch.setattr(MessagingDatabase, "begin_paid_hold_send", begin)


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
                str(frontend / "e2e/m11-2b-d2.mjs"),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            try:
                async with asyncio.timeout(85):
                    stdout, stderr = await process.communicate(payload.encode())
            finally:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
        finally:
            server.should_exit = True
            await serving
    rows = [json.loads(line) for line in stdout.splitlines()]
    for row in rows:
        record("chromium", **row)
    output = stderr.decode(errors="replace").replace(password, "[redacted]")
    assert process.returncode == 0, re.sub(r"https?://[^\s'\"<>]+", "[url]", output)
    return rows
