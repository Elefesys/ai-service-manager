from scripts import native_context_db_catalog as catalog


def test_cancelled_reminder_changes_only_its_rejection_and_catalog_pins():
    before = catalog.source_catalog(catalog.ROOT, "0061")
    after = catalog.source_catalog(catalog.ROOT, "0062")
    assert catalog.compare_embedded_profile(before)["result"] == "PASS"
    assert catalog.compare_embedded_profile(after)["result"] == "PASS"
    assert before["columns"] == after["columns"]
    old, new = before["functions"], after["functions"]
    profile = "platform.cancelled_appointment_reminder_schema_profile()"
    assert new.keys() - old.keys() == {profile}
    assert old.keys() <= new.keys()
    assert not new[profile]["runtime_execute"]
    assert {name for name in old if old[name] != new[name]} == {
        "platform.appointment_reminder_reject(platform.messaging_jobs,platform.appointment_reminders,text,timestamptz)",
        "platform.human_context_policy_command(uuid,uuid,text,text,text,bigint,jsonb,jsonb)",
        "platform.ai_provider_session(jsonb,boolean)",
    }
    assert all(old[name]["acl"] == new[name]["acl"] for name in old)
