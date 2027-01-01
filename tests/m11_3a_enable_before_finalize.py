"""G1: ENABLE commits before the stale check, or between its two M3 transactions."""

import asm.messaging.database as messaging
import m11_3a_stale_before_enqueue as check
import pytest
from m11_3a_off_unused_before_enqueue import (
    approval_pg as approval_pg,
)
from m11_3a_off_unused_before_enqueue import (
    assessment_pg as assessment_pg,
)
from m11_3a_off_unused_before_enqueue import (
    auth as auth,
)
from m11_3a_off_unused_before_enqueue import (
    before_setup,
    report,
)
from m11_3a_off_unused_before_enqueue import (
    db as db,
)
from m11_3a_off_unused_before_enqueue import (
    intake_pg as intake_pg,
)
from m11_3a_off_unused_before_enqueue import (
    portfolio_runtime_pg as portfolio_runtime_pg,
)
from m11_3a_off_unused_before_enqueue import (
    pricing_pg as pricing_pg,
)
from m11_3a_off_unused_before_enqueue import (
    scheduling_pg as scheduling_pg,
)
from m11_3a_off_unused_before_enqueue import (
    search_pg as search_pg,
)
from m11_3a_off_unused_before_enqueue import (
    seeded as seeded,
)
from m11_3a_off_unused_before_enqueue import (
    service_request_pg as service_request_pg,
)
from test_m2_1_postgres import query
from test_m3_1_native_context_postgres import policy

pytestmark = pytest.mark.integration


@pytest.mark.parametrize(
    ("when", "order"), [("before", "claimed"), ("between", "claimed"), ("between", "ready")]
)
async def test_activate_after_takeover(scheduling_pg, auth, monkeypatch, when, order):
    h = scheduling_pg
    actual_call = messaging.call
    actual_checkpoint = messaging.MessagingDatabase.checkpoint
    actual_command = check.owner_command
    enabled = []
    seen = []

    async def activate():
        assert not enabled
        receipt = (await policy(h, h.telegram_connection, "ENABLE"))["result"]
        enabled.append(receipt["accepted_policy"])
        assert enabled == ["ON"]
        report(
            "C0_enable",
            order=order,
            when=when,
            change=receipt["change"],
            policy=enabled[0],
            source=h.source_tree,
        )

    async def control(owner, token, url, body):
        value = await actual_command(owner, token, url, body)
        if url.endswith("/takeover") and when == "before":
            await activate()
        return value

    async def trace(connection, sql, params):
        value = await actual_call(connection, sql, params)
        if "platform.turn_execute(" in sql or "platform.turn_consumer_finalize(" in sql:
            if value.get("stale_ai_generation") is True or value["code"] == "STALE":
                event = (
                    "finalize" if "turn_consumer_finalize" in sql else "prepare",
                    value["code"],
                    "result" in value,
                    value["job_id"],
                    value["turn_id"],
                    value["turn_revision"],
                )
                seen.append(event)
                report("C0_database_reply", transition=event)
        return value

    async def checkpoint(database, step):
        await actual_checkpoint(database, step)
        if when == "between" and step == "turn_after_commit" and seen and not enabled:
            assert seen[-1][:3] == ("prepare", "SNAPSHOT", False)
            [pending] = await query(
                h,
                """SELECT status, turn_input->>'schema_version' AS v,
                    turn_input ? 'stale_ai_generation' AS saved,
                    lease_until>clock_timestamp() AS held
                  FROM platform.messaging_jobs WHERE id=:j""",
                j=seen[-1][3],
            )
            assert tuple(pending.values()) == ("RUNNING", "2", False, True)
            await activate()

    monkeypatch.setattr(check, "open_case", before_setup)
    monkeypatch.setattr(check, "owner_command", control)
    monkeypatch.setattr(messaging, "call", trace)
    monkeypatch.setattr(messaging.MessagingDatabase, "checkpoint", checkpoint)
    await check.test_takeover_before_enqueue(h, auth, monkeypatch, order)
    assert enabled == ["ON"]
    expected = (
        [("prepare", "STALE", False)]
        if when == "before"
        else [("prepare", "SNAPSHOT", False), ("finalize", "STALE", False)]
    )
    assert [row[:3] for row in seen] == expected
    assert len({row[3:] for row in seen}) == 1
    [final] = await query(
        h,
        """SELECT j.status,j.turn_outcome,j.attempt_count,
               (SELECT count(*) FROM platform.turn_consumer_receipts r WHERE r.job_id=j.id) AS receipts
           FROM platform.messaging_jobs j WHERE j.id=:j""",
        j=seen[-1][3],
    )
    assert tuple(final.values()) == ("SUCCEEDED", "STALE", 1, 0)
