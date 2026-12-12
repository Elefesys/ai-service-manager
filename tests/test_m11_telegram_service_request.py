"""The Telegram service-request revision preserves the existing runtime grants."""

from scripts import native_context_db_catalog as catalog


def test_0057_admits_no_new_runtime_functions_and_preserves_calendar_finish():
    previous = catalog.source_catalog(catalog.ROOT, "0056")
    current = catalog.source_catalog(catalog.ROOT, "0057")

    def runtime_functions(snapshot):
        return {name for name, row in snapshot["functions"].items() if row["runtime_execute"]}

    assert runtime_functions(current) == runtime_functions(previous)
    assert current["columns"] == previous["columns"]
    calendar = "platform.scheduling_intent_command(uuid,uuid,uuid,text,jsonb)"
    assert current["functions"][calendar] == previous["functions"][calendar]
    catalog.compare_embedded_profile(current)
