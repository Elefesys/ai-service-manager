from scripts import native_context_db_catalog as catalog


def test_withdrawal_preserves_the_existing_runtime_capabilities():
    before = catalog.source_catalog(catalog.ROOT, "0058")
    after = catalog.source_catalog(catalog.ROOT, "0059")
    for signature in (
        "platform.ai_runtime_command(uuid,uuid,text,jsonb)",
        "platform.telegram_service_request_observe(platform.messaging_jobs,platform.ai_runs,jsonb)",
        "platform.accepted_quote_turn(platform.messaging_jobs)",
        "platform.accepted_quote_turn_replay(uuid,bytea)",
    ):
        assert before["functions"][signature] == after["functions"][signature]
    assert {
        signature
        for signature, definition in before["functions"].items()
        if definition["runtime_execute"]
    } == {
        signature
        for signature, definition in after["functions"].items()
        if definition["runtime_execute"]
    }
    assert catalog.compare_embedded_profile(after)["result"] == "PASS"
