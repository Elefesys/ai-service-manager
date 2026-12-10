"""U6/U7 through Platform Ops cookies, PostgreSQL and the normal Telegram worker."""

import asyncio
import json
from datetime import datetime
from uuid import uuid4

import pytest
from asm.foundation import Settings
from asm.messaging.database import MessagingDatabase
from asm.messaging.worker import Worker
from m10_ops_recovery_fixtures import (
    NEIGHBOR_LABEL,
    OPS,
    PRIVATE_MARKER,
    WORKSPACE_LABEL,
    delivery_job,
    domain_counts,
    queue_case,
    recovery_operator,
    recovery_path,
    request_waiting_for_expiry,
    workspace_path,
)
from m10_platform_ops_fixtures import OPS_LOGIN, OWNER_LOGIN, browser_session
from m10_support_access_fixtures import prepared_support
from sqlalchemy import text
from test_m2_1_postgres import messaging as messaging
from test_m2_1_postgres import query
from test_m2_3_db_postgres import ingress
from test_m2_3_db_postgres import telegram as telegram
from test_m10_platform_ops_postgres import ORIGIN, denied
from test_m10_support_access_postgres import command, issue, sign_in
from test_tenancy_postgres import UA, A, B
from test_tenancy_postgres import db as db
from test_tenancy_postgres import seeded as seeded

pytestmark = pytest.mark.integration


async def submit(client, headers, action, target, version, *, workspace=A, key=None, reason=None):
    return await client.post(
        recovery_path(action, target, workspace),
        headers=headers | {"Idempotency-Key": str(key or uuid4())},
        json={"reason": reason or "Проверка исходного задания", "version": str(version)},
    )


async def incidents(client, workspace=A):
    response = await client.get(workspace_path(workspace) + "/diagnostics")
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    assert PRIVATE_MARKER not in response.text
    return response.json()


def find(data, identity):
    return next(item for item in data["items"] if item["id"] == str(identity))


async def test_retry_and_replay_keep_original_work_and_refuse_unknown_after_restart(telegram):
    h = telegram
    settings = Settings(auth_origins=(ORIGIN,), auth_peer_limit=400)
    async with queue_case(h) as case:
        async with browser_session(settings) as ops:
            headers = await sign_in(ops, case.operator.login, case.operator.password, ops=True)
            listed = await ops.get(OPS + "/workspaces", params={"q": "u67-"})
            assert listed.status_code == 200
            labels = {item["label"]: item for item in listed.json()["items"]}
            assert labels[WORKSPACE_LABEL]["id"] == str(A)
            assert labels[WORKSPACE_LABEL]["has_dead_jobs"]
            assert labels[NEIGHBOR_LABEL]["id"] == str(B)

            data = await incidents(ops)
            assert set(data["permissions"]) == {"retry", "replay"}
            ready, unknown = find(data, case.retry["id"]), find(data, case.unknown["id"])
            assert (ready["state"], ready["reason_code"], ready["blocked_reason"]) == (
                "READY",
                "DEPENDENCY_UNAVAILABLE",
                None,
            )
            assert ready["correlation_id"] == str(case.retry["correlation_id"])
            assert ready["external_started_at"] is None
            assert (unknown["delivery_status"], unknown["blocked_reason"]) == (
                "UNKNOWN",
                "UNKNOWN_EXTERNAL_RESULT",
            )
            assert (
                datetime.fromisoformat(unknown["external_started_at"])
                == case.unknown["dispatch_started_at"]
            )
            empty = await incidents(ops, B)
            assert empty["items"] == [] and empty["permissions"] == []
            neighbor = (await ops.get(workspace_path(B) + "/health")).json()
            assert neighbor["inbox"]["depth"] == neighbor["outbox"]["depth"] == 0
            assert any(connection["state"] == "UNOBSERVED" for connection in neighbor["telegram"])

            denied(
                await submit(
                    ops, headers, "retry", case.retry["id"], ready["version"], workspace=B
                ),
                403,
                "ACCESS_DENIED",
            )
            stale = await submit(ops, headers, "retry", case.retry["id"], int(ready["version"]) - 1)
            assert stale.status_code == 200 and stale.json()["reason_code"] == "STALE_TARGET"
            await query(
                h,
                """UPDATE platform.workspace_memberships SET status='REVOKED'
                   WHERE workspace_id=:ws AND user_account_id=:owner RETURNING workspace_id""",
                ws=A,
                owner=UA,
            )
            revoked_owner = await submit(ops, headers, "retry", case.retry["id"], ready["version"])
            assert revoked_owner.json()["reason_code"] == "OWNER_RIGHTS_REQUIRED"
            await query(
                h,
                """UPDATE platform.workspace_memberships SET status='ACTIVE'
                   WHERE workspace_id=:ws AND user_account_id=:owner RETURNING workspace_id""",
                ws=A,
                owner=UA,
            )

            before = await domain_counts(h)
            key = uuid4()
            first, second = await asyncio.gather(
                *(
                    submit(ops, headers, "retry", case.retry["id"], ready["version"], key=key)
                    for _ in range(2)
                )
            )
            assert first.status_code == second.status_code == 200
            accepted = first.json()
            assert second.json() == accepted
            assert (
                accepted["status"],
                accepted["reason_code"],
                accepted["job_id"],
                accepted["outbox_id"],
            ) == (
                "ACCEPTED",
                "RETRY_SCHEDULED",
                str(case.retry["id"]),
                str(case.retry["outbox_id"]),
            )
            denied(
                await submit(
                    ops,
                    headers,
                    "retry",
                    case.retry["id"],
                    ready["version"],
                    key=key,
                    reason="Другое основание",
                ),
                409,
                "INVALID_REQUEST",
            )
            assert (await delivery_job(h, case.retry["outbox_id"]))["attempt_count"] == 1
            worker = Worker(MessagingDatabase(h.runtime.engine), h.adapter, telegram=case.client)
            assert await worker.run_once()
            assert case.wire.sends == 2
            delivered = await delivery_job(h, case.retry["outbox_id"])
            assert (delivered["id"], delivered["status"], delivered["delivery_status"]) == (
                case.retry["id"],
                "SUCCEEDED",
                "SENT",
            )
            assert delivered["attempt_count"] == 2
            assert find(await incidents(ops), case.retry["id"])["delivery_status"] == "SENT"

            block = await submit(ops, headers, "retry", case.unknown["id"], unknown["version"])
            assert block.status_code == 200 and block.json()["status"] == "DENIED"
            assert block.json()["reason_code"] == "UNKNOWN_EXTERNAL_RESULT"
            applied = find(data, case.inbox_id)
            replay_key = uuid4()
            same_event = await submit(
                ops, headers, "replay", case.inbox_id, applied["version"], key=replay_key
            )
            assert same_event.status_code == 200
            replayed = same_event.json()
            assert (replayed["status"], replayed["reason_code"], replayed["event_result"]) == (
                "COMPLETED",
                "ALREADY_APPLIED",
                "PROCESSED",
            )
            assert replayed["inbox_id"] == str(case.inbox_id)
            assert replayed["job_id"] == str(case.inbound_job_id)
            assert replayed["message_id"] == str(case.message_id)
            assert replayed["domain_ids"]["conversation_id"] == str(case.conversation_id)

        # A new application session and Worker repeat only durable reads/results.
        async with browser_session(settings) as restarted:
            headers = await sign_in(
                restarted, case.operator.login, case.operator.password, ops=True
            )
            assert (
                await submit(
                    restarted, headers, "retry", case.retry["id"], ready["version"], key=key
                )
            ).json() == accepted
            assert (
                await submit(
                    restarted, headers, "replay", case.inbox_id, applied["version"], key=replay_key
                )
            ).json() == replayed
            assert not await Worker(
                MessagingDatabase(h.runtime.engine), h.adapter, telegram=case.client
            ).run_once()
            assert case.wire.sends == 2 and await domain_counts(h) == before
            assert await delivery_job(h, case.unknown["outbox_id"]) == case.unknown
            await query(
                h,
                """UPDATE platform.ops_recovery_permissions SET revoked_at=clock_timestamp()
                   WHERE user_account_id=:actor AND workspace_id=:ws AND action='retry' RETURNING action""",
                actor=case.operator.id,
                ws=A,
            )
            denied(
                await submit(
                    restarted, headers, "retry", case.retry["id"], ready["version"], key=key
                ),
                403,
                "ACCESS_DENIED",
            )

        receipts = await query(
            h,
            """SELECT id,actor_id,action,target_id,command_key,expected_state,reason,correlation_id,status
                 FROM platform.ops_recovery_receipts WHERE actor_id=:actor AND command_key=:key""",
            actor=case.operator.id,
            key=key,
        )
        assert len(receipts) == 1
        receipt = receipts[0]
        assert receipt["actor_id"] == case.operator.id and receipt["action"] == "retry"
        assert (
            receipt["target_id"] == case.retry["id"]
            and receipt["expected_state"] == ready["version"]
        )
        assert receipt["reason"] == "Проверка исходного задания"
        assert str(receipt["correlation_id"]) == accepted["correlation_id"]
        audit = await query(
            h,
            """SELECT actor_id,actor_kind,workspace_id,action,target_id,expected_state,reason,
                      command_key,occurred_at,correlation_id,outcome,reason_code
                 FROM platform.ops_recovery_audit WHERE actor_id=:actor ORDER BY occurred_at""",
            actor=case.operator.id,
        )
        assert {(a["action"], a["outcome"], a["reason_code"]) for a in audit} >= {
            ("retry", "ACCEPTED", "RETRY_SCHEDULED"),
            ("retry", "DENIED", "UNKNOWN_EXTERNAL_RESULT"),
            ("retry", "DENIED", "ACCESS_DENIED"),
            ("replay", "COMPLETED", "ALREADY_APPLIED"),
        }
        assert all(a["actor_kind"] == "PLATFORM_OPERATOR" for a in audit)
        assert PRIVATE_MARKER not in str(audit)
        print(
            "U6/U7",
            json.dumps(
                {
                    "retry_job": str(case.retry["id"]),
                    "retry_outbox": str(case.retry["outbox_id"]),
                    "send_message_calls": [1, 2, case.wire.sends],
                    "unknown_job": str(case.unknown["id"]),
                    "unknown_dispatch_boundary": unknown["external_started_at"],
                    "replayed_inbox": replayed["inbox_id"],
                    "replayed_message": replayed["message_id"],
                    "unchanged_domain_counts": before,
                }
            ),
        )


async def test_business_session_and_u5_read_grant_do_not_authorize_recovery(db):
    settings = Settings(auth_origins=(ORIGIN,), auth_peer_limit=400)
    async with prepared_support(db) as support:
        platform = support.platform
        async with browser_session(settings) as owner, browser_session(settings) as ops:
            owner_headers = await sign_in(owner, OWNER_LOGIN, platform.password)
            ops_headers = await sign_in(ops, OPS_LOGIN, platform.password, ops=True)
            grant = await issue(
                owner, support.a, owner_headers, "u67-read-only", command(support.operator)
            )
            assert (await ops.get(support.a.ops_url(grant["id"]))).status_code == 200
            denied(
                await owner.get(workspace_path(platform.workspace) + "/diagnostics"),
                403,
                "ACCESS_DENIED",
            )
            for client, headers in ((owner, owner_headers), (ops, ops_headers)):
                denied(
                    await submit(
                        client,
                        headers,
                        "retry",
                        platform.dead_job,
                        1,
                        workspace=platform.workspace,
                    ),
                    403,
                    "ACCESS_DENIED",
                )
        # The U5 fixture owns the synthetic operator; clear only its U7 audit child.
        async with support.migrator.begin() as connection:
            rows = (
                await connection.execute(
                    text("""
                      DELETE FROM platform.ops_recovery_audit
                      WHERE actor_id=:actor AND workspace_id=:ws
                      RETURNING action,outcome,reason_code
                    """),
                    {"actor": support.operator, "ws": platform.workspace},
                )
            ).all()
            assert rows == [("retry", "DENIED", "ACCESS_DENIED")]


async def test_replay_wakes_the_pending_inbox_job_for_the_existing_handler(telegram):
    h = telegram
    original = await ingress(h)
    await query(
        h,
        """UPDATE platform.messaging_jobs SET available_at=clock_timestamp()+interval '5 minutes'
           WHERE id=:job RETURNING id""",
        job=original["job_id"],
    )
    async with (
        recovery_operator(h.migrator, A, ("replay",)) as operator,
        browser_session(Settings(auth_origins=(ORIGIN,))) as ops,
    ):
        headers = await sign_in(ops, operator.login, operator.password, ops=True)
        before = await domain_counts(h)
        pending = find(await incidents(ops), original["inbox_id"])
        assert pending["state"] == "PENDING"
        key = uuid4()
        accepted = (
            await submit(ops, headers, "replay", original["inbox_id"], pending["version"], key=key)
        ).json()
        assert (accepted["status"], accepted["reason_code"], accepted["job_id"]) == (
            "ACCEPTED",
            "REPLAY_SCHEDULED",
            original["job_id"],
        )
        assert await h.worker.run_once()
        current = find(await incidents(ops), original["inbox_id"])
        assert current["state"] == "PROCESSED"
        assert (
            await submit(ops, headers, "replay", original["inbox_id"], pending["version"], key=key)
        ).json() == accepted
        applied = (
            await submit(ops, headers, "replay", original["inbox_id"], current["version"])
        ).json()
        assert applied["reason_code"] == "ALREADY_APPLIED"
        assert applied["inbox_id"] == original["inbox_id"]
        assert applied["job_id"] == original["job_id"]
        (canonical,) = await query(
            h,
            "SELECT message_id FROM platform.inbox_events WHERE workspace_id=:ws AND id=:id",
            ws=A,
            id=original["inbox_id"],
        )
        assert applied["message_id"] == str(canonical["message_id"])
        assert (await domain_counts(h)) == before | {"messages": before["messages"] + 1}
        assert h.adapter.calls == 0


async def test_retry_refuses_expired_session_and_fresh_session_continues_original_job(telegram):
    h = telegram
    async with (
        queue_case(h) as case,
        browser_session(Settings(auth_origins=(ORIGIN,), auth_peer_limit=400)) as ops,
    ):
        headers = await sign_in(ops, case.operator.login, case.operator.password, ops=True)
        job, box = case.retry["id"], case.retry["outbox_id"]
        before = await delivery_job(h, box)
        worker = Worker(h.kernel, h.adapter, telegram=case.client)
        refused_key = uuid4()
        response = await request_waiting_for_expiry(
            h.migrator,
            ops,
            "SELECT id FROM platform.messaging_jobs WHERE id=:target FOR UPDATE",
            job,
            lambda: submit(ops, headers, "retry", job, before["version"], key=refused_key),
        )
        denied(response, 401, "SESSION_REQUIRED")
        assert await delivery_job(h, box) == before
        assert not await worker.run_once() and case.wire.sends == 1
        assert (
            await query(
                h,
                "SELECT id FROM platform.ops_recovery_audit WHERE command_key=:key",
                key=refused_key,
            )
            == []
        )

        headers = await sign_in(ops, case.operator.login, case.operator.password, ops=True)
        accepted = await submit(ops, headers, "retry", job, before["version"])
        assert accepted.status_code == 200
        result = accepted.json()
        assert (result["reason_code"], result["job_id"], result["outbox_id"]) == (
            "RETRY_SCHEDULED",
            str(job),
            str(box),
        )
        assert await worker.run_once()
        delivered = await delivery_job(h, box)
        assert (delivered["id"], delivered["status"], delivered["delivery_status"]) == (
            job,
            "SUCCEEDED",
            "SENT",
        )
        unknown = case.unknown
        refusal = await submit(ops, headers, "retry", unknown["id"], unknown["version"])
        assert refusal.status_code == 200
        assert (refusal.json()["status"], refusal.json()["reason_code"]) == (
            "DENIED",
            "UNKNOWN_EXTERNAL_RESULT",
        )
        assert not await worker.run_once() and case.wire.sends == 2
        assert await delivery_job(h, unknown["outbox_id"]) == unknown
        audit = await query(
            h,
            "SELECT outcome,reason_code FROM platform.ops_recovery_audit WHERE receipt_id=:id",
            id=result["id"],
        )
        assert audit == [{"outcome": "ACCEPTED", "reason_code": "RETRY_SCHEDULED"}]
        print(
            f"R1 Retry 401 job={job} outbox={box} available_at={before['available_at'].isoformat()} "
            f"version={before['version']} retained, sends=0; fresh session {delivered['status']}/"
            f"{delivered['delivery_status']} sends=1 receipt={result['id']}; "
            f"UNKNOWN job={unknown['id']} additional_sends=0",
            flush=True,
        )


async def test_pending_replay_preserves_due_time_when_session_expires_behind_job_lock(telegram):
    h = telegram
    event = await ingress(h)
    due_sql = "SELECT available_at,version,status FROM platform.messaging_jobs WHERE id=:job"
    await query(
        h,
        """UPDATE platform.messaging_jobs SET available_at=clock_timestamp()+interval '5 minutes'
           WHERE id=:job RETURNING id""",
        job=event["job_id"],
    )
    before = await query(h, due_sql, job=event["job_id"])
    counts = await domain_counts(h)
    async with (
        recovery_operator(h.migrator, A, ("replay",)) as operator,
        browser_session(Settings(auth_origins=(ORIGIN,))) as ops,
    ):
        headers = await sign_in(ops, operator.login, operator.password, ops=True)
        item = find(await incidents(ops), event["inbox_id"])
        response = await request_waiting_for_expiry(
            h.migrator,
            ops,
            "SELECT id FROM platform.messaging_jobs WHERE id=:target FOR UPDATE",
            event["job_id"],
            lambda: submit(ops, headers, "replay", event["inbox_id"], item["version"]),
        )
        denied(response, 401, "SESSION_REQUIRED")
        assert not await h.worker.run_once()
        assert await query(h, due_sql, job=event["job_id"]) == before
        assert await domain_counts(h) == counts
        headers = await sign_in(ops, operator.login, operator.password, ops=True)
        assert find(await incidents(ops), event["inbox_id"]) == item
        print(
            f"R1 Replay 401 inbox={event['inbox_id']} job={event['job_id']} status=PENDING "
            f"version={item['version']} available_at={before[0]['available_at'].isoformat()} messages=0",
            flush=True,
        )


async def test_completed_replay_receipt_requires_live_session_after_receipt_wait(telegram):
    h = telegram
    async with (
        queue_case(h) as case,
        browser_session(Settings(auth_origins=(ORIGIN,), auth_peer_limit=400)) as ops,
    ):
        headers = await sign_in(ops, case.operator.login, case.operator.password, ops=True)
        event = find(await incidents(ops), case.inbox_id)
        counts = await domain_counts(h)
        key = uuid4()
        stored = await submit(ops, headers, "replay", case.inbox_id, event["version"], key=key)
        assert stored.status_code == 200 and stored.json()["message_id"] == str(case.message_id)
        response = await request_waiting_for_expiry(
            h.migrator,
            ops,
            "SELECT id FROM platform.ops_recovery_receipts WHERE id=:target FOR UPDATE",
            stored.json()["id"],
            lambda: submit(ops, headers, "replay", case.inbox_id, event["version"], key=key),
        )
        denied(response, 401, "SESSION_REQUIRED")
        headers = await sign_in(ops, case.operator.login, case.operator.password, ops=True)
        replay = await submit(ops, headers, "replay", case.inbox_id, event["version"], key=key)
        assert replay.status_code == 200 and replay.json() == stored.json()
        assert await domain_counts(h) == counts
        print(
            f"R1 Replay receipt 401; fresh session receipt={stored.json()['id']} "
            f"inbox={case.inbox_id} message={case.message_id} retained",
            flush=True,
        )
