"""The internal scan hint selects the HUMAN consumer without changing the claim payload."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from asm.messaging.errors import Code, MessagingError
from asm.messaging.results import HumanTurnJobClaim, ScanStep, TurnJobClaim, parse_claim
from asm.messaging.worker import Worker
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError


@pytest.fixture
def scan():
    now = datetime.now(UTC)
    job = uuid4()
    return {
        "step": "CLAIMED",
        "scan_until": now,
        "at": now,
        "id": job,
        "claim": {
            "kind": "PROCESS_TURN",
            "step": "TEST_CONSUME",
            "job_id": job,
            "workspace_id": uuid4(),
            "connection_id": uuid4(),
            "turn_id": uuid4(),
            "turn_revision": 2,
            "inbox_id": None,
            "outbox_id": None,
            "claim_token": uuid4(),
            "lease_until": now + timedelta(seconds=30),
            "correlation_id": uuid4(),
            "attempt_count": 1,
        },
    }


def test_human_marker_is_only_in_the_scan_envelope(scan):
    ordinary = ScanStep.model_validate(scan).claimed_job()
    human = ScanStep.model_validate(scan | {"human_ingress": True}).claimed_job()
    assert type(ordinary) is TurnJobClaim and type(human) is HumanTurnJobClaim
    assert human.model_dump() == ordinary.model_dump()
    assert parse_claim(human.model_dump()) == ordinary
    with pytest.raises(ValidationError):
        parse_claim(scan["claim"] | {"human_ingress": True})


@pytest.mark.parametrize(
    "step", ["GROUP", "MEDIA", "GUARDED_TEXT", "ESCALATE_OWNER", "AI_GENERATE"]
)
def test_human_marker_is_rejected_for_other_turn_steps(scan, step):
    scan["claim"]["step"] = step
    with pytest.raises(ValidationError):
        ScanStep.model_validate(scan | {"human_ingress": True}).claimed_job()


@pytest.mark.parametrize("marker", ["true", 1, None])
def test_human_marker_requires_a_boolean(scan, marker):
    with pytest.raises(ValidationError):
        ScanStep.model_validate(scan | {"human_ingress": marker})


def test_human_marker_requires_the_claimed_scan_position(scan):
    with pytest.raises(ValidationError):
        ScanStep.model_validate(scan | {"step": "BUSY", "human_ingress": True})
    with pytest.raises(ValueError, match="scan position"):
        ScanStep.model_validate(scan | {"id": uuid4(), "human_ingress": True}).claimed_job()


async def test_worker_uses_m3_only_for_the_human_claim(scan):
    database = SimpleNamespace(process_turn=AsyncMock(return_value=None))
    ai = SimpleNamespace(
        database=SimpleNamespace(messaging=database),
        enqueue=AsyncMock(side_effect=MessagingError(Code.NOT_ALLOWED)),
    )
    worker = Worker(database, object(), ai=ai)

    human = ScanStep.model_validate(scan | {"human_ingress": True}).claimed_job()
    await worker.execute(human)
    database.process_turn.assert_awaited_once_with(human)
    ai.enqueue.assert_not_awaited()

    ordinary = ScanStep.model_validate(scan).claimed_job()
    with pytest.raises(MessagingError, match="NOT_ALLOWED"):
        await worker.execute(ordinary)
    ai.enqueue.assert_awaited_once_with(ordinary)
    database.process_turn.assert_awaited_once_with(human)


@pytest.mark.parametrize(
    ("step", "code", "recheck"),
    [
        ("TEST_CONSUME", Code.AI_STALE, True),
        ("TEST_CONSUME", Code.STALE_CLAIM, False),
        ("TEST_CONSUME", None, False),
        ("GUARDED_TEXT", Code.AI_STALE, False),
        ("ESCALATE_OWNER", Code.AI_STALE, False),
    ],
)
async def test_worker_rechecks_only_ai_stale_source_consume(scan, step, code, recheck):
    scan["claim"]["step"] = step
    claim = ScanStep.model_validate(scan).claimed_job()
    database = SimpleNamespace(finish_stale_turn=AsyncMock())
    refusal = MessagingError(code) if code is not None else SQLAlchemyError("lost acknowledgement")
    ai = SimpleNamespace(
        database=SimpleNamespace(messaging=database), enqueue=AsyncMock(side_effect=refusal)
    )
    worker = Worker(database, object(), ai=ai)

    if recheck:
        await worker.execute(claim)
        database.finish_stale_turn.assert_awaited_once_with(claim)
    else:
        with pytest.raises(type(refusal)) as raised:
            await worker.execute(claim)
        assert raised.value is refusal
        database.finish_stale_turn.assert_not_awaited()
    ai.enqueue.assert_awaited_once_with(claim)
