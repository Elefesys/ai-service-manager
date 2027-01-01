"""C0 regression for PR 106. Observe one OFF_UNUSED claim before and after two switches."""

import pytest
from asm.conversations.turns import TurnSnapshotV2, consume, parse_snapshot
from test_m11_human_turn_routing_postgres import (
    application,
    assert_turn_completed,
    observe_enqueues,
    owner,
    query,
    read,
    source_turn,
    turn_jobs,
)
from test_m11_human_turn_routing_postgres import db as db
from test_m11_human_turn_routing_postgres import search_pg as search_pg
from test_m11_human_turn_routing_postgres import seeded as seeded

pytestmark = pytest.mark.integration
MARKER = "stale_ai_generation"


class RollBackProbe(Exception):
    """Leave no prepared input before the real worker runs."""


async def observe(h, claim, cid, mode, generation):
    current = await read(h, cid)
    assert (current["policy"], current["control_mode"], int(current["control_generation"])) == (
        "OFF_UNUSED",
        mode,
        generation,
    )
    with pytest.raises(RollBackProbe):
        async with h.kernel.admit_job(claim.job_id, claim.claim_token) as unit:
            assert unit.claim == claim
            raw = await unit._execute("SELECT platform.turn_execute(:job, :token)")
            assert raw["code"] == "SNAPSHOT"
            # Independent read-only fixture observation. It never feeds data to the worker.
            [row] = await query(
                h,
                """SELECT t.control_generation AS captured,c.control_generation AS live,
                     t.activation_fence_seq AS fence, t.control_generation<c.control_generation AS stale
                   FROM platform.messaging_jobs j
                   JOIN app.conversation_turns t ON (t.workspace_id,t.connection_id,t.id,t.revision)
                     =(j.workspace_id,j.connection_id,j.turn_id,j.turn_revision)
                   JOIN app.conversations c ON (c.workspace_id,c.connection_id,c.id)
                     =(t.workspace_id,t.connection_id,t.conversation_id)
                   JOIN app.channel_connections a ON (a.workspace_id,a.id)=(c.workspace_id,c.connection_id)
                   WHERE j.id=:j AND j.turn_id=:t AND c.id=:c AND j.step='TEST_CONSUME'
                     AND j.status='RUNNING' AND t.state='READY' AND t.ingress_control_mode='AI'
                     AND a.human_context_policy='OFF_UNUSED'""",
                j=claim.job_id,
                t=claim.turn_id,
                c=cid,
            )
            assert (row["captured"], row["live"]) == (2, generation)
            assert row["fence"] is not None
            assert row["stale"] is (generation > 2)
            raise RollBackProbe
    [job] = await query(
        h,
        """SELECT status,attempt_count,turn_input,version,
                  (SELECT count(*) FROM platform.turn_consumer_receipts WHERE job_id=:j) AS receipts
           FROM platform.messaging_jobs WHERE id=:j""",
        j=claim.job_id,
    )
    assert (job["status"], job["attempt_count"], job["turn_input"], job["receipts"]) == (
        "RUNNING",
        1,
        None,
        0,
    )
    signal = {MARKER: raw[MARKER]} if MARKER in raw else {}
    payload = {k: v for k, v in raw.items() if k != MARKER}
    snapshot = parse_snapshot(payload)
    assert type(snapshot) is TurnSnapshotV2 and snapshot.control_generation == 2
    for field in ("job_id", "workspace_id", "connection_id", "turn_id", "turn_revision"):
        assert getattr(snapshot, field) == getattr(claim, field)
    print(
        "C0",
        claim.job_id,
        claim.turn_id,
        mode,
        generation,
        row["stale"],
        signal,
        snapshot.snapshot_digest,
    )
    return payload, job["version"], signal


@pytest.mark.parametrize("route", ["m3_control", "worker"])
async def test_old_off_unused_claim_after_second_resume(search_pg, route):
    h = search_pg
    cid, claim, _ = await source_turn(h)
    initial = await observe(h, claim, cid, "AI", 2)
    await owner(h, cid, "TAKEOVER")
    human = await observe(h, claim, cid, "HUMAN", 3)
    await owner(h, cid, "RESUME")
    resumed = await observe(h, claim, cid, "AI", 4)
    assert initial[:2] == human[:2] == resumed[:2]
    turn = {"id": claim.turn_id}
    siblings = [job for job in await turn_jobs(h, turn) if job["id"] != claim.job_id]
    worker, model = application(h)
    with observe_enqueues(h) as enqueues:
        if route == "m3_control":
            # A separate claim proves the ordinary M3 receipt contract in isolation.
            prepared = await h.kernel.process_turn(claim)
            assert prepared == parse_snapshot(initial[0])
            completed = await h.kernel.finish_turn(claim, consume(prepared))
            assert completed.code == "STALE" and not enqueues
        else:
            await worker.execute(claim)
            assert enqueues == [claim.job_id]
        assert not model.requests and h.adapter.calls == 0
    closed = await turn_jobs(h, turn)
    assert [job for job in closed if job["id"] != claim.job_id] == siblings
    assert_turn_completed(
        [job for job in closed if job["step"] in ("GROUP", "TEST_CONSUME")], "STALE"
    )
    receipt = await h.kernel.replay_turn(claim.job_id, claim.claim_token)
    assert receipt.code == "STALE" and receipt.input_control_generation == 2
    assert receipt.snapshot_digest == initial[0]["snapshot_digest"]
    for field in ("job_id", "workspace_id", "connection_id", "turn_id", "turn_revision"):
        assert getattr(receipt, field) == getattr(claim, field)
    assert await h.kernel.replay_turn(claim.job_id, claim.claim_token) == receipt
    [stored] = await query(
        h, "SELECT turn_input FROM platform.messaging_jobs WHERE id=:j", j=claim.job_id
    )
    assert stored["turn_input"] == {
        k: v for k, v in initial[0].items() if k not in ("code", "job_id")
    }
    print("C0", route, claim.job_id, receipt.code, "replay OK")
    assert initial[2] == {}
    if route == "worker":
        assert human[2].get(MARKER) is True and resumed[2].get(MARKER) is True
