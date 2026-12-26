from scripts import native_context_db_catalog as catalog


def test_paid_confirmation_changes_only_delivery_and_catalog_pins():
    before = catalog.source_catalog(catalog.ROOT, "0060")
    after = catalog.source_catalog(catalog.ROOT, "0061")
    assert catalog.compare_embedded_profile(before)["result"] == "PASS"
    assert catalog.compare_embedded_profile(after)["result"] == "PASS"
    assert before["columns"] == after["columns"]
    old, new = before["functions"], after["functions"]
    profile = "platform.paid_confirmation_context_schema_profile()"
    assert new.keys() - old.keys() == {profile}
    assert not old.keys() - new.keys()
    assert not new[profile]["runtime_execute"]
    assert {name for name in old if old[name] != new[name]} == {
        "platform.paid_hold_delivery_scope(platform.messaging_jobs)",
        "platform.human_context_policy_command(uuid,uuid,text,text,text,bigint,jsonb,jsonb)",
        "platform.ai_provider_session(jsonb,boolean)",
    }
    assert all(old[name]["acl"] == new[name]["acl"] for name in old)
