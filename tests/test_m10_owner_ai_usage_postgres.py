"""Owner usage reads the durable facts of a Business on PostgreSQL."""

import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest.mock import patch
from uuid import UUID, uuid4

import httpx
import pytest
from asm.ai.contracts import Cost, KnowledgeGatewayConfig, Usage
from asm.ai.database import AIDatabase
from asm.ai.runtime_contracts import CallCompletion
from asm.ai.vision import VisionClient
from asm.knowledge.embeddings import EmbeddingClient
from asm.messaging.results import AIJobClaim
from m5_knowledge_search_fixtures import db as db
from m5_knowledge_search_fixtures import (
    knowledge_command,
    knowledge_state,
    owner_unit,
    wire_response,
)
from m5_knowledge_search_fixtures import search_pg as search_pg
from m5_knowledge_search_fixtures import seeded as seeded
from m5_portfolio_fixtures import asset, call, session, vision_completion
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_m2_1_schema_postgres import _migrate
from test_m3_1_native_context_postgres import scalar
from test_m4_agent import config
from test_m4_delivery_postgres import application, enrollment, source_turn
from test_m4_runtime_postgres import budget
from test_m5_knowledge_search_embeddings import body as embedding_body
from test_m5_portfolio_runtime_postgres import bridge
from test_m5_vision_pixels import body as vision_body
from test_m5_vision_pixels import pixel_input
from test_tenancy_postgres import BA, BA2, BB, PROVIDER, UA, UB, A, B, raw_context

pytestmark = pytest.mark.integration
PERIOD_FROM = datetime(2026, 1, 1, tzinfo=UTC)
PERIOD_TO = datetime(2026, 1, 2, tzinfo=UTC)
TICK = timedelta(microseconds=1)
USAGE = "SELECT platform.owner_ai_usage(:business,:period_from,:period_to)"


async def reserve_usage_vision(h, business):
    owner = bridge(h)
    uploaded, _ = await asset(owner, business=business)
    reserved = await call(
        owner,
        "vision_owner_reserve",
        [
            business,
            uploaded["asset_id"],
            uploaded["version_id"],
            await session(owner, business=business),
        ],
    )
    assert reserved["status"] == "RESERVED"
    return reserved


async def complete_usage_vision(h, business, reserved, client):
    aid, ticket = UUID(reserved["analysis_id"]), UUID(reserved["ticket"])
    await call(bridge(h), "vision_authorize", [business, aid, ticket])
    outcome = await client.complete(
        pixel_input(), deadline=datetime.fromisoformat(reserved["deadline"])
    )
    async with h.kernel._transaction() as connection:
        receipt = (
            await connection.execute(
                text("SELECT platform.vision_complete(:id,:ticket,CAST(:outcome AS jsonb))"),
                {"id": aid, "ticket": ticket, "outcome": json.dumps(outcome)},
            )
        ).scalar_one()
    assert receipt["state"] == outcome["kind"]


async def reserve_usage_embedding(h, business, source_text):
    saved = (
        await knowledge_command(
            h,
            "KNOWLEDGE_SAVE",
            {
                "schema_version": 1,
                "source_id": None,
                "expected_source_version": "0",
                "title": "M10.1C synthetic source",
                "format": "TEXT",
                "text": source_text,
                "source_label": "Controlled owner source",
                "author_label": None,
                "service_id": None,
                "category": None,
                "claim_key": None,
                "effective_from": None,
                "effective_until": None,
            },
            business=business,
        )
    )["result"]
    state = await knowledge_state(h, business=business)
    source = next(s for s in state["sources"] if s["source_id"] == saved["source_id"])
    await knowledge_command(
        h,
        "KNOWLEDGE_CONFIRM",
        {
            "schema_version": 1,
            "source_id": source["source_id"],
            "expected_source_version": source["source_version"],
            "revision_id": source["head"]["revision_id"],
            "canonical_sha256": source["head"]["canonical_sha256"],
        },
        business=business,
    )
    state = await knowledge_state(h, business=business)
    built = await knowledge_command(
        h,
        "KNOWLEDGE_BUILD_CREATE",
        {
            "schema_version": 1,
            "expected_sources_hash": state["sources_hash"],
            "revision_ids": [source["head"]["revision_id"]],
        },
        business=business,
    )
    async with owner_unit(h) as unit:
        reserved = (
            await unit._execute(
                "SELECT platform.knowledge_build_reserve(:b,:build,0)",
                {"b": business, "build": UUID(built["result"]["build_id"])},
            )
        ).scalar_one()
    assert reserved["status"] == "RESERVED"
    return reserved


async def complete_usage_embedding(h, reserved, client):
    outcome = await client.complete(
        reserved["wire"],
        deadline=datetime.fromisoformat(reserved["deadline"]),
        wire_sha256=reserved["wire_sha256"],
    )
    receipt = await h.kernel.complete_embedding(
        UUID(reserved["call_id"]), UUID(reserved["ticket"]), outcome
    )
    assert receipt["state"] == outcome["kind"]


def usage_transport(provider_calls, kind, body=None):
    def send(request):
        provider_calls[kind] += 1
        assert provider_calls[kind] == 1 and request.method == "POST"
        if body is None:
            raise httpx.ReadTimeout("Controlled missing model response")
        return wire_response(body)

    return httpx.MockTransport(send)


async def read_usage_cases(h, cases):
    def period(start, end):
        return {"from": start.isoformat(), "to": end.isoformat()}

    facts, fact_at = {}, {}
    for kind, business, table, data, identifier in cases:
        fact = await scalar(
            h,
            f"""SELECT jsonb_build_object('id',id,'state',state,'request_id',{data}->'request_id',
                'usage',{data}->'usage','cost',{data}->'cost','error_code',{data}->'error_code',
                'at',coalesce(completed_at,reserved_at))
            FROM platform.{table} WHERE (workspace_id,business_id,id)=(:ws,:business,:id)""",
            ws=A,
            business=business,
            id=UUID(identifier),
        )
        assert fact["id"] == identifier
        fact_at[kind] = datetime.fromisoformat(fact.pop("at")).astimezone(UTC)
        facts[kind] = fact
    start = min(fact_at.values()).replace(second=0, microsecond=0)
    end = max(fact_at.values()).replace(second=0, microsecond=0) + timedelta(minutes=1)
    return {
        "period": period(start, end),
        "case_periods": {kind: period(at, at + TICK) for kind, at in fact_at.items()},
        "facts": facts,
    }


async def record_owner_usage_response_cases(h):
    """Record real completion states on a controlled transport for U3 and OWNER HTTP."""
    provider_calls = dict.fromkeys(("vision", "embedding", "unknown", "disabled"), 0)

    vision_response = vision_body()
    del vision_response["usage"]["cost"]
    vision = await reserve_usage_vision(h, BA)
    await complete_usage_vision(
        h, BA, vision, VisionClient(usage_transport(provider_calls, "vision", vision_response))
    )

    embedding_response = embedding_body()
    del embedding_response["usage"]["cost"]
    embedding = await reserve_usage_embedding(h, BA, "Synthetic source with valid usage counters.")
    await complete_usage_embedding(
        h,
        embedding,
        EmbeddingClient(usage_transport(provider_calls, "embedding", embedding_response)),
    )

    disabled = await reserve_usage_vision(h, BA2)
    # A default-off client must return without even entering its transport layer.
    with patch(
        "asm.ai.vision._bounded_http", side_effect=AssertionError("Disabled transport")
    ) as send:
        await complete_usage_vision(h, BA2, disabled, VisionClient())
        provider_calls["disabled"] = send.call_count
        send.assert_not_called()

    unknown = await reserve_usage_embedding(h, BA2, "Controlled timeout with no response.")
    await complete_usage_embedding(
        h, unknown, EmbeddingClient(usage_transport(provider_calls, "unknown"))
    )
    pending = await reserve_usage_vision(h, BA2)

    cases = (
        ("vision", BA, "vision_analyses", "completion", vision["analysis_id"]),
        ("embedding", BA, "knowledge_embedding_calls", "outcome", embedding["call_id"]),
        ("disabled", BA2, "vision_analyses", "completion", disabled["analysis_id"]),
        ("unknown", BA2, "knowledge_embedding_calls", "outcome", unknown["call_id"]),
        ("pending", BA2, "vision_analyses", "completion", pending["analysis_id"]),
    )
    observed = await read_usage_cases(h, cases)
    facts = observed["facts"]
    for kind, state, code, tokens in (
        ("vision", "ERROR", "COST_UNKNOWN", {"input_tokens": 100, "output_tokens": 50}),
        ("embedding", "ERROR", "COST_LIMIT", {"prompt_tokens": 8, "total_tokens": 8}),
        ("disabled", "ERROR", "DISABLED", {"input_tokens": None, "output_tokens": None}),
        ("unknown", "UNKNOWN", "TIMEOUT", {}),
        ("pending", "RESERVED", None, None),
    ):
        assert facts[kind] == {
            "id": facts[kind]["id"],
            "state": state,
            "error_code": code,
            "usage": tokens,
            "request_id": None,
            "cost": None
            if kind == "pending"
            else {"status": "UNKNOWN", "amount": None, "currency": "RUB"},
        }
    assert provider_calls == {"vision": 1, "embedding": 1, "unknown": 1, "disabled": 0}
    return observed | {
        "response_period": observed["period"],
        "control_business": str(BA2),
        "provider_calls": provider_calls,
    }


def vision_body_with_usage_details(cached_tokens, *, cost=None):
    response = vision_body()
    response["usage"] = {
        "prompt_tokens": 57,
        "completion_tokens": 11,
        "total_tokens": 68,
        "prompt_tokens_details": {"cached_tokens": cached_tokens},
    }
    if cost is not None:
        response["usage"]["cost"] = cost
    return response


async def record_owner_usage_detail_cases(h):
    """Record accepted and rejected details through the same controlled adapters."""
    provider_calls = dict.fromkeys(
        ("accepted_vision", "accepted_embedding", "rejected_vision", "rejected_embedding"), 0
    )
    cases = []
    for label, business, cached in (("accepted", BA, 2), ("rejected", BA2, -1)):
        vision = await reserve_usage_vision(h, business)
        vision_key = f"{label}_vision"
        await complete_usage_vision(
            h,
            business,
            vision,
            VisionClient(
                usage_transport(provider_calls, vision_key, vision_body_with_usage_details(cached))
            ),
        )
        cases.append((vision_key, business, "vision_analyses", "completion", vision["analysis_id"]))

        embedding = await reserve_usage_embedding(
            h, business, "Synthetic source for token details."
        )
        embedding_key = f"{label}_embedding"
        response = embedding_body()
        response["usage"] = {
            "prompt_tokens": 13,
            "completion_tokens": 0,
            "total_tokens": 13,
            "prompt_tokens_details": {"cached_tokens": cached},
        }
        await complete_usage_embedding(
            h, embedding, EmbeddingClient(usage_transport(provider_calls, embedding_key, response))
        )
        cases.append(
            (embedding_key, business, "knowledge_embedding_calls", "outcome", embedding["call_id"])
        )

    observed = await read_usage_cases(h, cases)
    unknown_cost = {"status": "UNKNOWN", "amount": None, "currency": "RUB"}
    for label, cached, vision_error, embedding_error in (
        ("accepted", 2, "COST_UNKNOWN", "COST_LIMIT"),
        ("rejected", -1, "USAGE_INVALID", "USAGE_INVALID"),
    ):
        vision_fact = observed["facts"][f"{label}_vision"]
        assert vision_fact == {
            "id": vision_fact["id"],
            "state": "ERROR",
            "request_id": None,
            "usage": {"input_tokens": 57, "output_tokens": 11},
            "cost": unknown_cost,
            "error_code": vision_error,
        }
        embedding_fact = observed["facts"][f"{label}_embedding"]
        assert embedding_fact == {
            "id": embedding_fact["id"],
            "state": "ERROR",
            "request_id": None,
            "usage": {
                "prompt_tokens": 13,
                "completion_tokens": 0,
                "total_tokens": 13,
                "prompt_tokens_details": {"cached_tokens": cached},
            },
            "cost": unknown_cost,
            "error_code": embedding_error,
        }
    assert provider_calls == dict.fromkeys(provider_calls, 1)
    return observed | {
        "business": str(BA),
        "control_business": str(BA2),
        "provider_calls": provider_calls,
    }


async def record_rejected_vision_with_cost(h):
    provider_calls = {"vision": 0}
    response = vision_body_with_usage_details(-1, cost="0.01")
    vision = await reserve_usage_vision(h, BA2)
    await complete_usage_vision(
        h, BA2, vision, VisionClient(usage_transport(provider_calls, "vision", response))
    )
    observed = await read_usage_cases(
        h, [("vision", BA2, "vision_analyses", "completion", vision["analysis_id"])]
    )
    assert observed["facts"]["vision"] == {
        "id": vision["analysis_id"],
        "state": "ERROR",
        "request_id": None,
        "usage": {"input_tokens": 57, "output_tokens": 11},
        "cost": {"status": "CONFIRMED", "amount": "0.01", "currency": "RUB"},
        "error_code": "USAGE_INVALID",
    }
    assert provider_calls == {"vision": 1}
    return observed | {"provider_calls": provider_calls}


async def seed_owner_ai_usage(connection, *, workspace, business, actor, start, end):
    """Store synthetic historical facts with valid foreign keys and no provider I/O."""
    common = {"ws": workspace, "business": business, "actor": actor}
    confirmed = vision_completion()
    confirmed["cost"]["amount"] = "0.010000001"
    returned_without_cost = vision_completion(kind="ERROR") | {
        "request_id": "usage-synthetic-returned",
        "error_code": "INVALID_RESPONSE",
    }
    vision = (
        (start - TICK, start, confirmed),
        (end - 2 * TICK, end - TICK, returned_without_cost),
        (start, start + TICK, vision_completion(kind="UNKNOWN")),
        (end - TICK, end, confirmed),
        (start, None, None),
    )
    assets, sessions = [], []
    for reserved, completed, outcome in vision:
        asset, session = uuid4(), uuid4()
        assets.append(asset)
        sessions.append(session)
        await connection.execute(
            text("""WITH asset AS (
                INSERT INTO platform.portfolio_assets(workspace_id,business_id,id,origin,created_by)
                VALUES (:ws,:business,:asset,'MY_WORK',:actor) RETURNING id
            ), version AS (
                INSERT INTO platform.portfolio_asset_versions(workspace_id,business_id,asset_id,id,
                  upload_id,expected_asset_version,storage_key,mime_type,size_bytes,sha256,created_by,expires_at)
                SELECT :ws,:business,id,:version,:upload,1,
                  'workspaces/'||CAST(:ws AS text)||'/portfolio/'||id||'/versions/'||CAST(:version AS text)||'/uploads/'||CAST(:upload AS text),
                  'image/png',1,repeat('a',64),:actor,clock_timestamp()+interval '60 seconds' FROM asset
                RETURNING id,asset_id
            ), session AS (
                INSERT INTO platform.portfolio_ai_sessions(workspace_id,business_id,id,actor_user_account_id,
                  profile_id,execution,eligibility,max_calls,max_cost,created_at,expires_at)
                VALUES (:ws,:business,:session,:actor,'SYNTHETIC_VISION_PORTFOLIO_V1','CONTROLLED','EVAL_ONLY',1,10,
                  :reserved-interval '1 second',:reserved+interval '30 seconds') RETURNING id
            )
            INSERT INTO platform.vision_analyses(workspace_id,business_id,source_kind,asset_id,asset_version_id,
              asset_epoch,source_sha256,vision_profile,preprocessing,schema_revision,identity_sha256,state,
              session_id,ticket_hash,reserved_at,deadline,completion,completed_at,created_by)
            SELECT :ws,:business,'OWNER_ASSET',version.asset_id,version.id,0,repeat('a',64),
              'polza_openai_gpt4omini_pixels_v1','exif_contain_white_rgb_png256_strip_v1','vision_result_v1',
              encode(sha256(convert_to(version.id::text,'UTF8')),'hex'),:state,session.id,
              sha256(convert_to(session.id::text,'UTF8')),:reserved,:reserved+interval '15 seconds',
              CAST(:outcome AS jsonb),:completed,:actor FROM version CROSS JOIN session"""),
            common
            | {
                "asset": asset,
                "version": uuid4(),
                "upload": uuid4(),
                "session": session,
                "reserved": reserved,
                "completed": completed,
                "state": outcome["kind"] if outcome else "RESERVED",
                "outcome": json.dumps(outcome) if outcome else None,
            },
        )

    build = uuid4()
    await connection.execute(
        text("""INSERT INTO platform.knowledge_builds(workspace_id,business_id,id,state,profile_id,
          preprocessing,manifest,manifest_hash,plan,chunk_count,created_by,created_at,deadline)
        SELECT :ws,:business,:build,'BUILDING','polza_openai_text_embedding3small_1536_cosine_v1',
          'nfc_crlf_ascii_trim_v1',manifest,encode(sha256(convert_to(manifest::text,'UTF8')),'hex'),
          '[[]]',1,:actor,:start,:start+interval '20 seconds'
        FROM (SELECT jsonb_build_array(jsonb_build_object('source_id',CAST(:build AS uuid),
          'revision_id',CAST(:build AS uuid))) AS manifest) AS fixture"""),
        common | {"start": start, "build": build},
    )
    embedding = (
        (
            start,
            start + TICK,
            {
                "kind": "SUCCESS",
                "usage": {"prompt_tokens": 1, "total_tokens": 1},
                "cost": {"status": "CONFIRMED", "amount": "0.02", "currency": "RUB"},
                "identity": {
                    "status": "CONFIRMED",
                    "source": "BODY",
                    "provider": "OpenAI",
                    "model": "openai/text-embedding-3-small",
                },
                "request_id": "usage-synthetic-embedding",
                "error_code": None,
            },
        ),
        (
            start,
            start + TICK,
            {
                "kind": "ERROR",
                "usage": {},
                "cost": {"status": "UNKNOWN", "amount": None, "currency": "RUB"},
                "identity": {
                    "status": "UNVERIFIED",
                    "source": "NONE",
                    "provider": None,
                    "model": None,
                },
                "request_id": None,
                "error_code": "DISABLED",
            },
        ),
        (end, None, None),
    )
    await connection.execute(
        text("""INSERT INTO platform.knowledge_embedding_calls(workspace_id,business_id,kind,build_id,
          batch_no,actor_user_account_id,profile_id,request_sha256,request_bytes,input_count,token_ceiling,
          ticket_hash,state,reserved_at,deadline,outcome,completed_at)
        VALUES (:ws,:business,'INDEX_BATCH',:build,:batch,:actor,'polza_openai_text_embedding3small_1536_cosine_v1',
          repeat('b',64),1,1,1,sha256(convert_to(CAST(:build AS text)||CAST(:batch AS text),'UTF8')),
          :state,:reserved,:reserved+interval '10 seconds',CAST(:outcome AS jsonb),:completed)"""),
        [
            common
            | {
                "build": build,
                "batch": batch,
                "reserved": reserved,
                "completed": completed,
                "state": outcome["kind"] if outcome else "RESERVED",
                "outcome": json.dumps(outcome) if outcome else None,
            }
            for batch, (reserved, completed, outcome) in enumerate(embedding)
        ],
    )
    return {"assets": assets, "sessions": sessions, "build": build}


async def clear_seed_owner_ai_usage(connection, *, workspace, business, seed):
    """Remove only the facts and parent rows created by this fixture."""
    for relation, where in (
        ("vision_analyses", "asset_id=ANY(CAST(:assets AS uuid[]))"),
        ("portfolio_asset_versions", "asset_id=ANY(CAST(:assets AS uuid[]))"),
        ("portfolio_assets", "id=ANY(CAST(:assets AS uuid[]))"),
        ("portfolio_ai_sessions", "id=ANY(CAST(:sessions AS uuid[]))"),
        ("knowledge_embedding_calls", "build_id=:build"),
        ("knowledge_builds", "id=:build"),
    ):
        await connection.execute(
            text(
                f"DELETE FROM platform.{relation} WHERE (workspace_id,business_id)=(:ws,:business) AND {where}"
            ),
            {"ws": workspace, "business": business, **seed},
        )


async def seed_dialogue_ai_usage(h, *, at, status="ESTIMATE", amount="0.015"):
    """Record one controlled USD completion through a real Business A turn and claim."""
    _, source, _ = await source_turn(h, native=True)
    cfg = KnowledgeGatewayConfig.model_validate(
        config(duration_seconds=120, currency="USD").model_dump()
        | {"prompt_revision": "conversation_v3"}
    )
    worker, _ = application(h, cfg=cfg)
    await worker.execute(source)
    delivery = await enrollment(h, source)
    claim = await h.kernel.claim_job("synthetic-usage", ai=True)
    assert isinstance(claim, AIJobClaim) and claim.job_id == delivery["job_id"]
    ai = AIDatabase(h.kernel, environment="TEST", delivery=True)
    run = await ai.prepare(claim, cfg, deadline=datetime.now(UTC) + timedelta(seconds=100))
    sequence = await ai.reserve(claim, run, budget().model_copy(update={"currency": "USD"}))
    await ai.complete(
        claim,
        run,
        sequence,
        CallCompletion(
            kind="OUTPUT",
            usage=Usage(input_tokens=2, output_tokens=1),
            cost=Cost(status=status, amount=Decimal(amount), currency="USD"),
        ),
    )
    # Keep period boundary tests independent of the wall clock.
    completed = await scalar(
        h,
        """UPDATE platform.ai_provider_calls SET reserved_at=:reserved,completed_at=:completed
        WHERE (workspace_id,run_id,sequence)=(:ws,:run,:sequence) RETURNING completed_at""",
        reserved=at - TICK,
        completed=at,
        ws=A,
        run=run.run_id,
        sequence=sequence,
    )
    assert completed == at


async def read_usage(h, *, workspace=A, actor=UA, business=BA, start=PERIOD_FROM, end=PERIOD_TO):
    async with h.runtime.engine.begin() as connection:
        await raw_context(connection, workspace, actor)
        return (
            await connection.execute(
                text(USAGE), {"business": business, "period_from": start, "period_to": end}
            )
        ).scalar_one()


async def ledger(h):
    return await scalar(
        h,
        """SELECT jsonb_build_array(
            (SELECT jsonb_agg(to_jsonb(r) ORDER BY workspace_id,run_id,sequence) FROM platform.ai_provider_calls r),
            (SELECT jsonb_agg(to_jsonb(r) ORDER BY id) FROM platform.vision_analyses r),
            (SELECT jsonb_agg(to_jsonb(r) ORDER BY id) FROM platform.knowledge_embedding_calls r),
            (SELECT count(*) FROM platform.messaging_jobs),
            (SELECT count(*) FROM app.outbox_events),
            (SELECT count(*) FROM app.audit_events))""",
    )


def counts(observed=0, unknown=0, pending=0, unverified=0):
    return {
        "observed_calls": observed,
        "unknown_cost_calls": unknown,
        "pending_reservations": pending,
        "unverified_attempts": unverified,
    }


def usage_payload(coverage, costs, *, workspace=A, business=BA):
    return {
        "workspace_id": str(workspace),
        "business_id": str(business),
        "source": "POSTGRESQL",
        "coverage": [
            {"kind": kind, "source": source, **part}
            for kind, source, part in zip(
                ("DIALOGUE", "VISION", "EMBEDDING"),
                ("AI_PROVIDER_CALLS", "VISION_ANALYSES", "KNOWLEDGE_EMBEDDING_CALLS"),
                coverage,
                strict=True,
            )
        ],
        "costs": costs,
        **{key: sum(part[key] for part in coverage) for key in counts()},
    }


async def test_populated_0051_preserves_business_usage_and_read_has_no_effects(search_pg):
    h = search_pg
    installed = "SELECT to_regprocedure('platform.owner_ai_usage(uuid,timestamptz,timestamptz)') IS NOT NULL"
    seeded = []
    try:
        await _migrate("downgrade", "0051")
        try:
            assert not await scalar(h, installed)
            await seed_dialogue_ai_usage(h, at=PERIOD_FROM + TICK)
            await seed_dialogue_ai_usage(h, at=PERIOD_TO - TICK, status="CONFIRMED", amount="0.02")
            async with h.migrator.begin() as connection:
                for workspace, business, actor in ((A, BA, UA), (B, BB, UB)):
                    seed = await seed_owner_ai_usage(
                        connection,
                        workspace=workspace,
                        business=business,
                        actor=actor,
                        start=PERIOD_FROM,
                        end=PERIOD_TO,
                    )
                    seeded.append((workspace, business, seed))
            before = await ledger(h)
        finally:
            await _migrate("upgrade", "0052")
            try:
                from generic_pg_schema import assert_schema

                async with h.migrator.connect() as connection:
                    await assert_schema(connection, "0052", "owner_ai_usage_schema_profile")
            finally:
                await _migrate("upgrade", "0058")

        await h.runtime.check()
        assert await scalar(h, installed)
        result = await read_usage(h)
        assert datetime.fromisoformat(result.pop("generated_at")).tzinfo is not None
        period = result.pop("period")
        assert {k: datetime.fromisoformat(value) for k, value in period.items()} == {
            "from": PERIOD_FROM,
            "to": PERIOD_TO,
        }
        rubles = {"status": "CONFIRMED", "currency": "RUB", "amount": "0.030000001", "calls": 2}
        usd = {"status": "CONFIRMED", "currency": "USD", "amount": "0.02", "calls": 1}
        estimate = {"status": "ESTIMATE", "currency": "USD", "amount": "0.015", "calls": 1}
        assert result == usage_payload(
            (counts(2), counts(2, 1, 1, 1), counts(1, 0, 0, 1)), [rubles, usd, estimate]
        )
        empty = await read_usage(h, business=BA2)
        assert {
            k: v for k, v in empty.items() if k not in {"period", "generated_at"}
        } == usage_payload((counts(), counts(), counts()), [], business=BA2)
        foreign = await read_usage(h, workspace=B, actor=UB, business=BB)
        assert {
            k: v for k, v in foreign.items() if k not in {"period", "generated_at"}
        } == usage_payload(
            (counts(), counts(2, 1, 1, 1), counts(1, 0, 0, 1)), [rubles], workspace=B, business=BB
        )
        next_window = await read_usage(h, start=PERIOD_TO, end=PERIOD_TO + TICK)
        assert next_window["coverage"][1] == {
            "kind": "VISION",
            "source": "VISION_ANALYSES",
            **counts(1),
        }
        assert next_window["coverage"][2] == {
            "kind": "EMBEDDING",
            "source": "KNOWLEDGE_EMBEDDING_CALLS",
            **counts(pending=1),
        }
        for kwargs, error in (
            ({"actor": PROVIDER}, "ACCESS_DENIED"),
            ({"workspace": B}, "ACCESS_DENIED"),
            ({"business": BB}, "NOT_FOUND"),
            ({"start": PERIOD_TO}, "INVALID_INPUT"),
        ):
            with pytest.raises(DBAPIError) as caught:
                await read_usage(h, **kwargs)
            assert caught.value.orig.sqlstate == "P3101"
            assert caught.value.orig.diag.message_primary == error
        for source in ("ai_provider_calls", "knowledge_embedding_calls", "vision_analyses"):
            with pytest.raises(DBAPIError) as caught:
                async with h.runtime.engine.begin() as connection:
                    await raw_context(connection)
                    await connection.execute(text(f"SELECT count(*) FROM platform.{source}"))
            assert caught.value.orig.sqlstate == "42501"
        # Migration 0056 adds an empty worker claim to each existing Vision row.
        for row in before[1]:
            row["turn_claim_hash"] = None
        assert await ledger(h) == before
    finally:
        async with h.migrator.begin() as connection:
            for workspace, business, seed in seeded:
                await clear_seed_owner_ai_usage(
                    connection, workspace=workspace, business=business, seed=seed
                )
