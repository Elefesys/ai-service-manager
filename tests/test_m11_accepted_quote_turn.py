from scripts import native_context_db_catalog as catalog


def test_accepted_quote_turn_keeps_the_telegram_v9_commit_and_finish_boundaries():
    before = catalog.source_catalog(catalog.ROOT, "0057")
    after = catalog.source_catalog(catalog.ROOT, "0058")
    for signature in (
        "platform.ai_runtime_command(uuid,uuid,text,jsonb)",
        "platform.ai_provider_enqueue(uuid,uuid,uuid)",
        "platform.telegram_service_request_observe(platform.messaging_jobs,platform.ai_runs,jsonb)",
    ):
        assert after["functions"][signature] == before["functions"][signature]
    for signature in (
        "platform.accepted_quote_turn(platform.messaging_jobs)",
        "platform.accepted_quote_turn_replay(uuid,bytea)",
    ):
        function = after["functions"][signature]
        assert not function["runtime_execute"] and not function["security_definer"]
