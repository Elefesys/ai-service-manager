from scripts import native_context_db_catalog as catalog


def test_cover_up_migration_keeps_existing_database_privileges():
    before = catalog.source_catalog(catalog.ROOT, "0059")
    after = catalog.source_catalog(catalog.ROOT, "0060")
    assert catalog.compare_embedded_profile(before)["result"] == "PASS"
    assert catalog.compare_embedded_profile(after)["result"] == "PASS"
    assert before["columns"] == after["columns"]
    old, new = before["functions"], after["functions"]
    added = set(new) - set(old)
    assert added == {
        "platform.telegram_cover_up_handoff_schema_profile()",
        "platform.telegram_intake_observe(platform.messaging_jobs,platform.ai_runs,jsonb)",
    }
    assert old.keys() <= new.keys()
    assert all(old[name]["acl"] == new[name]["acl"] for name in old)
    assert all(not new[name]["runtime_execute"] for name in added)
    for signature in (
        "platform.ai_delivery_select(platform.messaging_jobs,platform.ai_runs)",
        "platform.escalation_request_for_turn(uuid,uuid)",
        "platform.scheduling_intent_command(uuid,uuid,uuid,text,jsonb)",
        "platform.service_request_agent_begin(platform.ai_runs,platform.messaging_jobs,jsonb)",
        "platform.telegram_can_send(uuid,uuid,uuid,boolean)",
    ):
        assert old[signature] == new[signature]
