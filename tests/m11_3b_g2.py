"""G2: a Telegram text is accepted while AI owns the dialog, then the response is lost."""

import asyncio
from contextlib import AsyncExitStack
from datetime import datetime

import httpx
import m11_3a_g1_r4_fixtures as g1
import pytest
from asm.foundation import Settings
from m10_ops_recovery_fixtures import recovery_operator, workspace_path
from m10_platform_ops_fixtures import browser_session
from m11_3a_g1 import by_id, no_commercial
from m11_3a_g1_fixtures import ai_claim, control_body, counters, event, prefix, snapshot, views
from m11_3a_g1_r4 import bind_run
from m11_3b_g2_fixtures import InflightWire, consoles, observe_delivery, report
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
from m11_a1_fixtures import drain
from test_m2_1_postgres import query
from test_m2_3_db_postgres import EXTERNAL
from test_m3_1_native_context_postgres import scalar
from test_m10_platform_ops_postgres import ORIGIN
from test_m10_support_access_postgres import sign_in
from test_tenancy_postgres import UA, A

pytestmark = pytest.mark.integration
UNKNOWN = "UNKNOWN_EXTERNAL_RESULT"


def metrics(s, model, trace):
    wire = s.wire
    return counters(s, model) | {
        "model_entries": model.calls_entered,
        "begin": len(trace["begin"]),
        "finish": len(trace["finish"]),
        "posts": len(wire.posts),
        "effects": len(wire.effects),
        "lost": len(wire.lost),
        "cancelled": wire.cancelled,
    }


async def delivery(h, job_id):
    [row] = await query(
        h,
        """SELECT j.id AS job_id,j.status AS job_status,j.kind,j.version AS job_version,
                  j.attempt_count,j.error_code AS job_error,j.correlation_id,j.lease_until,
                  j.worker_id,j.claim_token IS NOT NULL AS claimed,j.completed_at AS job_completed_at,
                  j.last_attempt_id,j.last_outcome,j.last_provider_message_id,
                  b.id AS outbox_id,b.status AS box_status,b.version AS box_version,b.message_id,
                  b.attempt_id,b.dispatch_started_at,b.provider_message_id,b.error_code AS box_error
             FROM platform.messaging_jobs j JOIN app.outbox_events b
               ON (j.workspace_id,j.outbox_id,j.connection_id)=(b.workspace_id,b.id,b.connection_id)
            WHERE (j.workspace_id,j.id)=(:w,:job)""",
        w=A,
        job=job_id,
    )
    return dict(row)


async def prepare_reply(h, s, worker, model, inbound):
    await s.send(inbound)
    claim = await ai_claim(worker)
    await worker.execute(claim)
    saved = await snapshot(h, s.cid)
    [boundary] = model.seen
    run = bind_run(saved, boundary, s.resumed, claim)
    [selection] = saved["ai_deliveries"]
    [outbox] = saved["outbox"]
    source = by_id(saved["messages"], boundary["message"])
    member = by_id(saved["turn_messages"], source["id"], "message_id")
    inbox = by_id(saved["inbox"], member["origin_inbox_id"])
    inbound_job = by_id(saved["jobs"], inbox["id"], "inbox_id")
    [receipt] = await query(
        h,
        """SELECT id,update_id,connection_id,inbox_id,result_code FROM platform.telegram_update_receipts
             WHERE workspace_id=:w AND update_id=:update""",
        w=A,
        update=str(inbound["update_id"]),
    )
    [conversation] = saved["conversation"]
    assert receipt["result_code"] == "QUEUED" and receipt["inbox_id"] == inbox["id"]
    assert receipt["connection_id"] == conversation["connection_id"]
    assert inbox["message_id"] == source["id"] and inbox["status"] == "PROCESSED"
    assert inbox["result_code"] == "PROCESSED" and inbound_job["status"] == "SUCCEEDED"
    assert inbound_job["kind"] == "PROCESS_INBOX" and inbound_job["attempt_count"] == 1
    assert source["provider_message_id"] == str(inbound["business_message"]["message_id"])
    assert source["direction"] == "INBOUND" and source["provider_chat_id"] == s.wire.chat
    assert conversation["control_mode"] == "AI" and conversation["control_generation"] == 2
    assert (
        run["id"] == selection["run_id"] and run["result"] == selection["selected_kind"] == "reply"
    )
    assert by_id(saved["jobs"], claim.job_id)["status"] == "SUCCEEDED"
    assert (
        outbox["id"] == selection["outbox_id"] and outbox["message_id"] == selection["message_id"]
    )
    ready = await delivery(h, selection["send_job_id"])
    assert (ready["kind"], ready["job_status"], ready["box_status"], ready["attempt_count"]) == (
        "SEND_AI_TEXT",
        "READY",
        "PENDING",
        0,
    )
    assert (
        ready["attempt_id"] is ready["dispatch_started_at"] is ready["provider_message_id"] is None
    )
    assert not s.wire.posts and not s.wire.effects and len(model.requests) == 1
    shown = by_id((await views(s))[2], selection["message_id"], "message_id")
    assert shown["current"]["text"] == g1.OLD_REPLY and shown["delivery"]["status"] == "PENDING"
    no_commercial(saved)
    report(
        "reply",
        client=conversation["client_id"],
        conversation=s.cid,
        connection=conversation["connection_id"],
        resume=s.resumed["receipt_id"],
        native_context=run["native_revision"],
        generation=2,
        update=receipt["update_id"],
        webhook_receipt=receipt["id"],
        inbox=inbox["id"],
        inbox_job=inbound_job["id"],
        source=source["id"],
        source_version=boundary["source_version"],
        turn=run["turn_id"],
        turn_revision=run["turn_revision"],
        run=run["id"],
        generation_job=claim.job_id,
        selected=run["result"],
        **ready,
    )
    return inbox, inbound_job, run, ready, receipt


async def takeover_inflight(h, s, worker, model, ready, trace):
    wire = s.wire
    old_control, _, _ = await views(s)
    claim = await worker.database.claim_job(worker.worker_id)
    assert claim.kind == "SEND_AI_TEXT" and (claim.job_id, claim.outbox_id) == (
        ready["job_id"],
        ready["outbox_id"],
    )
    with observe_delivery(worker, trace):
        sending = asyncio.create_task(worker.execute(claim))
        try:
            async with asyncio.timeout(6):
                await wire.accepted.wait()
                paused = await delivery(h, claim.job_id)
                now = await scalar(h, "SELECT clock_timestamp()")
                assert (
                    paused["job_status"],
                    paused["box_status"],
                    paused["attempt_count"],
                    paused["claimed"],
                ) == ("RUNNING", "DISPATCHING", 1, True)
                assert paused["worker_id"] == worker.worker_id and paused["attempt_id"]
                assert (
                    paused["job_id"] == ready["job_id"]
                    and paused["outbox_id"] == ready["outbox_id"]
                )
                assert paused["provider_message_id"] is None
                assert (
                    paused["dispatch_started_at"] <= wire.effects[0] <= now < paused["lease_until"]
                )
                assert trace["begin"] == [claim.job_id] and not trace["finish"]
                assert wire.posts == ["POST"] and len(wire.effects) == 1
                assert wire.can_reply and not wire.release.is_set() and not sending.done()
                report(
                    "dispatching",
                    **paused,
                    accepted=wire.effects[0],
                    observed=now,
                    counters=metrics(s, model, trace),
                )

                command = await g1.post(
                    s.owner, s.token, prefix(s.cid) + "/takeover", control_body(old_control)
                )
                receipt = g1.accepted(command, "TAKEOVER_during_send")
                control, _, _ = await views(s)
                observed = await scalar(h, "SELECT clock_timestamp()")
                accepted = datetime.fromisoformat(receipt["accepted_at"])
                assert receipt["operation"] == "TAKEOVER" and receipt["previous_mode"] == "AI"
                assert control["control_mode"] == receipt["accepted_mode"] == "HUMAN"
                assert control["control_generation"] == receipt["accepted_generation"] == "3"
                assert control["context_version"] == old_control["context_version"]
                assert now <= accepted <= observed < paused["lease_until"]
                assert await delivery(h, claim.job_id) == paused
                assert not sending.done() and not wire.release.is_set() and not wire.lost
                report(
                    "takeover",
                    receipt=receipt["receipt_id"],
                    audit=receipt["audit_event_id"],
                    accepted=accepted,
                    observed=observed,
                    generation=3,
                )
        finally:
            wire.release.set()
            await sending

    current = await delivery(h, claim.job_id)
    assert len(wire.lost) == 1 and wire.cancelled == 0
    assert observed <= wire.lost[0] <= current["job_completed_at"] < paused["lease_until"]
    assert trace["finish"] == [
        {
            "job": claim.job_id,
            "attempt": paused["attempt_id"],
            "outcome": "UNKNOWN",
            "provider_id": None,
            "error": UNKNOWN,
        }
    ]
    for field in (
        "job_id",
        "outbox_id",
        "message_id",
        "attempt_id",
        "dispatch_started_at",
        "correlation_id",
    ):
        assert current[field] == paused[field]
    assert current["job_status"] == "DEAD" and current["job_error"] == UNKNOWN
    assert current["box_status"] == "UNKNOWN" and current["box_error"] == UNKNOWN
    assert current["provider_message_id"] is current["last_provider_message_id"] is None
    assert (
        current["last_attempt_id"] == current["attempt_id"] and current["last_outcome"] == "UNKNOWN"
    )
    assert current["lease_until"] is current["worker_id"] is None and not current["claimed"]
    assert current["attempt_count"] == 1
    report("unknown", **current, response_lost=wire.lost[0], counters=metrics(s, model, trace))
    return command, current


async def ops_view(ops, known, inbox, run, private):
    response = await ops.get(workspace_path() + "/diagnostics")
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    if any(secret in response.text for secret in private):
        pytest.fail("Private G2 data is present in Ops diagnostics")
    data = response.json()
    assert set(data["permissions"]) == {"retry", "replay"}
    jobs = [row for row in data["items"] if row["kind"] == "job"]
    [incident] = jobs
    assert (incident["id"], incident["subject_id"], incident["correlation_id"]) == (
        str(known["job_id"]),
        str(known["outbox_id"]),
        str(known["correlation_id"]),
    )
    assert datetime.fromisoformat(incident["external_started_at"]) == known["dispatch_started_at"]
    assert (incident["state"], incident["delivery_status"], incident["reason_code"]) == (
        "UNKNOWN",
        "UNKNOWN",
        UNKNOWN,
    )
    assert incident["action"] is None and incident["version"] == str(known["job_version"])
    assert incident["job_kind"] == "SEND_AI_TEXT" and incident["ai"]["run_id"] == str(run["id"])
    assert incident["ai"]["status"] == "SELECTED" and incident["ai"]["provider_outcome"] == "OUTPUT"
    applied = by_id(data["items"], inbox["id"])
    assert applied["kind"] == "event" and applied["state"] == "PROCESSED"
    assert applied["action"] == "replay" and applied["blocked_reason"] is None
    assert applied["version"] == str(inbox["version"]) and applied["subject_id"] == str(
        inbox["message_id"]
    )
    response = await ops.get(workspace_path() + "/health")
    assert response.status_code == 200
    if any(secret in response.text for secret in private):
        pytest.fail("Private G2 data is present in Ops health")
    health = response.json()
    assert health["jobs"]["expired_leases"]["count"] == 0
    assert (
        health["jobs"]["dead"]["count"] == 1
        and health["jobs"]["dead"]["items"][0]["id"] == incident["id"]
    )
    return health["workspace"]["label"], incident, applied


async def recovery_records(h, operator, commands):
    records = {}
    for table in ("ops_recovery_receipts", "ops_recovery_audit"):
        records[table] = await query(
            h,
            f"SELECT * FROM platform.{table} WHERE actor_id=:actor ORDER BY id",
            actor=operator.id,
        )
        assert len(records[table]) == len(commands)
    for command in commands:
        body = command["body"]
        receipt = by_id(records["ops_recovery_receipts"], body["id"])
        audit = by_id(records["ops_recovery_audit"], body["id"], "receipt_id")
        for row in (receipt, audit):
            assert row["actor_id"] == operator.id and row["workspace_id"] == A
            assert row["action"] == body["action"] and str(row["target_id"]) == body["target_id"]
            assert str(row["command_key"]) == command["key"]
            assert row["expected_state"] == command["command"]["version"]
            assert (
                row["reason"] == command["command"]["reason"]
                and row["reason_code"] == body["reason_code"]
            )
            assert str(row["correlation_id"]) == body["correlation_id"]
        assert (
            audit["actor_kind"] == "PLATFORM_OPERATOR"
            and audit["outcome"] == receipt["status"] == body["status"]
        )
        report(
            "ops_receipt",
            status=body["status"],
            reason=body["reason_code"],
            receipt=body["id"],
            audit=audit["id"],
            target=body["target_id"],
            version=receipt["expected_state"],
            job=body["job_id"],
            correlation=body["correlation_id"],
        )
    return records


async def restart(h, s, worker, trace):
    async with AsyncExitStack() as stack:
        restarted, adapter = g1.new_worker(h, s, worker, stack)
        assert restarted.database._engine.pool is not worker.database._engine.pool
        assert restarted.worker_id != worker.worker_id
        with observe_delivery(restarted, trace):
            recovered = await restarted.database.recover_expired()
            await drain(h, restarted)
        assert recovered == 0 and adapter.calls_entered == 0
    return recovered


@pytest.mark.asyncio
async def test_m11_3b_g2(scheduling_pg, auth, monkeypatch):
    h = scheduling_pg

    async def reject_external(_transport, _request):
        pytest.fail("Unexpected network request outside the synthetic boundaries")

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", reject_external)
    monkeypatch.setattr(g1, "R4Wire", InflightWire)
    settings = Settings(auth_origins=(ORIGIN,))
    trace = {"begin": [], "finish": []}
    async with (
        g1.open_case(h, auth, monkeypatch, reply_profile=True) as (s, _, _, webhook),
        recovery_operator(h.migrator, A, ("retry", "replay")) as operator,
        browser_session(settings) as ops,
    ):
        await sign_in(ops, operator.login, operator.password, ops=True)
        worker, model = (await s.start())()
        assert worker.ai.settings.data_profile == "SYNTHETIC_INTAKE_V1"
        assert worker.ai.settings.config.prompt_revision == "conversation_v7"
        assert worker.ai.settings.config.route.execution == "FAKE"
        assert worker.ai.settings.config.route.eligibility == "EVAL_ONLY"
        [original] = (await snapshot(h, s.cid))["conversation"]
        s.wire.chat = original["provider_chat_id"]
        inbound = event(100002, 502, g1.OLD_QUESTION)
        inbox, inbound_job, run, ready, webhook_receipt = await prepare_reply(
            h, s, worker, model, inbound
        )
        takeover, unknown = await takeover_inflight(h, s, worker, model, ready, trace)
        stable = await snapshot(h, s.cid)
        public = await views(s)
        [controlled] = stable["conversation"]
        assert controlled["control_mode"] == public[0]["control_mode"] == "HUMAN"
        assert controlled["control_generation"] == int(public[0]["control_generation"]) == 3
        receipt = by_id(stable["controls"], takeover["body"]["result"]["receipt_id"])
        assert receipt["actor_user_account_id"] == UA
        output = by_id(public[2], unknown["message_id"], "message_id")
        assert output["direction"] == "OUTBOUND" and output["current"]["text"] == g1.OLD_REPLY
        assert (output["delivery"]["status"], output["delivery"]["error_code"]) == (
            "UNKNOWN",
            UNKNOWN,
        )
        no_commercial(stable)
        totals = metrics(s, model, trace)
        expected = {
            "model": 1,
            "model_entries": 1,
            "begin": 1,
            "finish": 1,
            "posts": 1,
            "effects": 1,
            "send": 1,
            "accepted": 0,
            "lost": 1,
            "cancelled": 0,
            "shop": 0,
        }
        assert {k: totals[k] for k in expected} == expected

        telegram = worker.telegram.settings
        private = (
            g1.OLD_QUESTION,
            g1.OLD_REPLY,
            EXTERNAL,
            s.wire.chat,
            auth.password.get_secret_value(),
            operator.password,
            telegram.token.get_secret_value(),
            telegram.webhook_secret.get_secret_value(),
        )
        ops_initial = await ops_view(ops, unknown, inbox, run, private)
        label, incident, applied = ops_initial
        report("ops_unknown", incident=incident, event=applied, permissions=["retry", "replay"])

        async def unchanged(step, **results):
            after = await snapshot(h, s.cid)
            assert [field for field in stable if after[field] != stable[field]] == []
            assert await delivery(h, unknown["job_id"]) == unknown
            assert await ops_view(ops, unknown, inbox, run, private) == ops_initial
            now = await views(s)
            assert now[2] == public[2]
            for index in (0, 1):
                for field in ("control_mode", "control_generation", "context_version"):
                    assert now[index][field] == public[index][field]
            assert metrics(s, model, trace) == totals
            report(
                step,
                jobs=len(after["jobs"]),
                messages=len(after["messages"]),
                outbox=len(after["outbox"]),
                counters=totals,
                **results,
            )

        async with consoles(s, auth, operator) as browser:
            data = dict(
                workspace_label=label,
                message=output["message_id"],
                message_count=len(public[2]),
                reply=g1.OLD_REPLY,
                question=g1.OLD_QUESTION,
                job=incident["id"],
                outbox=incident["subject_id"],
                run=incident["ai"]["run_id"],
                correlation=incident["correlation_id"],
                started=incident["external_started_at"],
            )
            assert await browser("observe", label="unknown", **data) == "observed"
            await unchanged("after_restart", recovered=await restart(h, s, worker, trace))

            await webhook(inbound)
            repeated = await g1.post(
                s.owner, s.token, takeover["path"], takeover["command"], key=takeover["key"]
            )
            assert repeated["status"] == 200 and repeated["body"] == takeover["body"] | {
                "outcome": "REPLAY"
            }
            [same_receipt] = await query(
                h,
                "SELECT id,update_id,connection_id,inbox_id,result_code FROM platform.telegram_update_receipts WHERE id=:id",
                id=webhook_receipt["id"],
            )
            assert same_receipt == webhook_receipt
            await unchanged("after_webhook_takeover_repeat", webhook=1, takeover=1)

            retry = await browser("retry", job=incident["id"], version=incident["version"])
            assert retry["status"] == 200 and retry["body"]["status"] == "DENIED"
            assert retry["body"]["reason_code"] == UNKNOWN
            assert (
                retry["body"]["job_id"] == incident["id"]
                and retry["body"]["outbox_id"] == incident["subject_id"]
            )
            assert retry["body"]["domain_correlation_id"] == incident["correlation_id"]
            assert retry["command"]["version"] == str(unknown["job_version"])
            await unchanged("after_retry")

            replay = await browser("replay", inbox=applied["id"])
            assert replay["status"] == 200 and replay["body"]["status"] == "COMPLETED"
            assert (
                replay["body"]["reason_code"] == "ALREADY_APPLIED"
                and replay["body"]["event_result"] == "PROCESSED"
            )
            assert replay["body"]["inbox_id"] == str(inbox["id"])
            assert replay["body"]["job_id"] == str(inbound_job["id"]) != incident["id"]
            assert replay["body"]["message_id"] == str(inbox["message_id"])
            assert replay["body"]["domain_correlation_id"] == applied["correlation_id"]
            linked = {
                key: value
                for key, value in replay["body"]["domain_ids"].items()
                if value is not None
            }
            assert linked == {"conversation_id": str(s.cid)}
            assert replay["command"]["version"] == str(inbox["version"])
            await unchanged("after_replay")

            commands = (retry, replay)
            persisted = await recovery_records(h, operator, commands)
            async with browser_session(settings) as fresh_ops:
                headers = await sign_in(fresh_ops, operator.login, operator.password, ops=True)
                assert fresh_ops.cookies.get("asm_ops_session_local") is not None
                for command in commands:
                    response = await fresh_ops.post(
                        command["path"],
                        json=command["command"],
                        headers=headers | {"Idempotency-Key": command["key"]},
                    )
                    assert (
                        response.status_code == command["status"]
                        and response.json() == command["body"]
                    )
            assert await recovery_records(h, operator, commands) == persisted
            await unchanged(
                "after_recovery_commands_and_restart",
                commands_repeated=2,
                receipts=2,
                audits=2,
                recovered=await restart(h, s, worker, trace),
            )
            assert await browser("observe", label="after_recovery", **data) == "observed"
