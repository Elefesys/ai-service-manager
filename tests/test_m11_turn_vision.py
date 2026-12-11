"""Verify the scope of the runtime capability and preserve historical COMMIT policy."""

import pytest
from asm.ai.vision import VisionClient
from asm.foundation import create_worker
from asm.messaging.errors import Code, MessagingError

from scripts import native_context_db_catalog as catalog


def test_vision_dependency_requires_the_synthetic_intake_worker():
    with pytest.raises(MessagingError) as error:
        create_worker(None, None, environment="TEST", ai_vision=VisionClient())
    assert error.value.code == Code.INVALID_INPUT


def test_0056_grants_only_the_turn_operation_and_preserves_telegram_commit():
    previous = catalog.source_catalog(catalog.ROOT, "0055")
    current = catalog.source_catalog(catalog.ROOT, "0056")
    telegram_commit = "platform.ai_runtime_command(uuid,uuid,text,jsonb)"
    assert current["functions"][telegram_commit] == previous["functions"][telegram_commit]
    additions = set(current["functions"]) - set(previous["functions"])
    assert {sig for sig in additions if current["functions"][sig]["runtime_execute"]} == {
        "platform.turn_vision(uuid,uuid,uuid,text,uuid,uuid)",
    }
    assert current["columns"]["platform.vision_analyses"] == [
        *previous["columns"]["platform.vision_analyses"],
        "turn_claim_hash",
    ]
