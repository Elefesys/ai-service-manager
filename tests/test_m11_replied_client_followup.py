from scripts import native_context_db_catalog as catalog


def test_replied_followup_changes_only_the_rejection_and_catalog_pins():
    before = catalog.source_catalog(catalog.ROOT, "0064")
    after = catalog.source_catalog(catalog.ROOT, "0065")
    assert catalog.compare_embedded_profile(before)["result"] == "PASS"
    assert catalog.compare_embedded_profile(after)["result"] == "PASS"
    assert before["columns"] == after["columns"]
    old, new = before["functions"], after["functions"]
    profile = "platform.replied_client_followup_schema_profile()"
    assert new.keys() - old.keys() == {profile}
    assert old.keys() <= new.keys()
    assert not new[profile]["runtime_execute"]
    assert {name for name in old if old[name] != new[name]} == {
        "platform.client_question_reject(platform.messaging_jobs,platform.client_question_followups,text)",
        "platform.human_context_policy_command(uuid,uuid,text,text,text,bigint,jsonb,jsonb)",
        "platform.ai_provider_session(jsonb,boolean)",
    }
    assert all(old[name]["acl"] == new[name]["acl"] for name in old)
