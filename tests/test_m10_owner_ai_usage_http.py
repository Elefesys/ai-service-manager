"""M10.1C HTTP contract and selected-Business authority on real PostgreSQL."""

import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from asm.foundation import Settings, create_app
from m5_knowledge_search_fixtures import search_pg as search_pg
from pydantic import SecretStr
from sqlalchemy import text
from test_auth_contract import OfflineDatabase
from test_auth_postgres import auth as auth
from test_auth_postgres import login
from test_m5_portfolio_runtime_postgres import portfolio_runtime_pg as portfolio_runtime_pg
from test_m10_owner_ai_usage_postgres import (
    clear_seed_owner_ai_usage,
    counts,
    ledger,
    record_owner_usage_detail_cases,
    record_owner_usage_response_cases,
    record_rejected_vision_with_cost,
    seed_owner_ai_usage,
    usage_payload,
)
from test_tenancy_postgres import BA, BA2, BB, UA, A, B
from test_tenancy_postgres import db as db
from test_tenancy_postgres import seeded as seeded

ROUTE = "/api/v1/workspaces/{workspace_id}/businesses/{business_id}/ai-usage"
PERIOD = {"from": "2026-03-01T07:00:00+07:00", "to": "2026-03-02T00:00:00.001Z"}
CANONICAL_PERIOD = {"from": "2026-03-01T00:00:00.000000Z", "to": "2026-03-02T00:00:00.001000Z"}


def path(workspace=A, business=BA):
    return ROUTE.format(workspace_id=workspace, business_id=business)


def assert_error(response, status, code):
    assert response.status_code == status
    assert response.json() == {"error": {"code": code}}
    assert response.headers["cache-control"] == "no-store"


async def read_usage_twice(h, auth, cases, windows):
    baseline = await ledger(h)
    provider_calls = dict(cases["provider_calls"])
    reads = []
    for _ in range(2):
        snapshot = []
        for business, period in windows:
            response = await auth.client.get(path(business=business), params=period)
            assert response.status_code == 200
            data = response.json()
            assert {k: datetime.fromisoformat(v) for k, v in data.pop("period").items()} == {
                k: datetime.fromisoformat(v) for k, v in period.items()
            }
            data.pop("generated_at")
            snapshot.append(data)
        reads.append(snapshot)
    assert await ledger(h) == baseline
    assert cases["provider_calls"] == provider_calls
    assert reads[0] == reads[1]
    return reads[0]


def test_owner_ai_usage_openapi_snapshot():
    settings = Settings(
        environment="TEST",
        database_url=SecretStr("postgresql+psycopg://asm_runtime:unused@localhost/asm_test"),
    )
    api = create_app(settings, OfflineDatabase()).openapi()
    assert api == json.loads(Path("contracts/openapi.json").read_text())
    assert set(api["paths"][ROUTE]) == {"get"}
    operation = api["paths"][ROUTE]["get"]
    assert "requestBody" not in operation
    assert {
        (parameter["name"], parameter["in"], parameter["required"], parameter["schema"]["format"])
        for parameter in operation["parameters"]
    } == {
        ("workspace_id", "path", True, "uuid"),
        ("business_id", "path", True, "uuid"),
        ("from", "query", True, "date-time"),
        ("to", "query", True, "date-time"),
    }
    assert set(operation["responses"]) == {"200", "401", "403", "404", "422", "503"}
    schemas = api["components"]["schemas"]
    assert all(
        schemas[name]["additionalProperties"] is False
        for name in (
            "OwnerAIUsage",
            "OwnerAIUsagePeriod",
            "OwnerAIUsageCoverage",
            "OwnerAIUsageCost",
        )
    )
    assert schemas["OwnerAIUsageCost"]["properties"]["amount"]["type"] == "string"


@pytest.mark.integration
async def test_owner_ai_usage_http_scope_and_live_role(auth):
    assert_error(await auth.client.get(path(), params=PERIOD), 401, "SESSION_REQUIRED")
    assert (await login(auth)).status_code == 200
    counts = dict(
        observed_calls=0, unknown_cost_calls=0, pending_reservations=0, unverified_attempts=0
    )
    for business in (BA, BA2):
        started = datetime.now(UTC)
        response = await auth.client.get(path(business=business), params=PERIOD)
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        result = response.json()
        generated = result.pop("generated_at")
        instant = datetime.strptime(generated, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=UTC)
        assert started <= instant <= datetime.now(UTC)
        assert result == {
            "workspace_id": str(A),
            "business_id": str(business),
            "period": CANONICAL_PERIOD,
            "source": "POSTGRESQL",
            **counts,
            "coverage": [
                {"kind": "DIALOGUE", "source": "AI_PROVIDER_CALLS", **counts},
                {"kind": "VISION", "source": "VISION_ANALYSES", **counts},
                {"kind": "EMBEDDING", "source": "KNOWLEDGE_EMBEDDING_CALLS", **counts},
            ],
            "costs": [],
        }

    assert_error(await auth.client.get(path(B, BB), params=PERIOD), 403, "ACCESS_DENIED")
    for business in (BB, uuid4()):
        assert_error(
            await auth.client.get(path(business=business), params=PERIOD), 404, "NOT_FOUND"
        )
    async with auth.migrator.begin() as connection:
        await connection.execute(
            text("UPDATE app.businesses SET status='ARCHIVED' WHERE (workspace_id,id)=(:ws,:id)"),
            {"ws": A, "id": BA2},
        )
    assert_error(await auth.client.get(path(business=BA2), params=PERIOD), 404, "NOT_FOUND")
    async with auth.migrator.begin() as connection:
        await connection.execute(
            text(
                "UPDATE platform.workspace_memberships SET role='ADMIN' "
                "WHERE (workspace_id,user_account_id)=(:ws,:id)"
            ),
            {"ws": A, "id": UA},
        )
    assert_error(await auth.client.get(path(), params=PERIOD), 403, "ACCESS_DENIED")
    async with auth.migrator.begin() as connection:
        await connection.execute(
            text(
                "UPDATE platform.workspace_memberships SET status='REVOKED' "
                "WHERE (workspace_id,user_account_id)=(:ws,:id)"
            ),
            {"ws": A, "id": UA},
        )
    assert_error(await auth.client.get(path(), params=PERIOD), 403, "ACCESS_DENIED")


@pytest.mark.integration
async def test_owner_ai_usage_http_stored_counts_cost_and_period(auth):
    assert (await login(auth)).status_code == 200
    async with auth.migrator.begin() as connection:
        seed = await seed_owner_ai_usage(
            connection,
            workspace=A,
            business=BA,
            actor=UA,
            start=datetime.fromisoformat(PERIOD["from"]),
            end=datetime.fromisoformat(PERIOD["to"]),
        )
    try:
        response = await auth.client.get(path(), params=PERIOD)
        assert response.status_code == 200
        data = response.json()
        assert data["period"] == CANONICAL_PERIOD
        assert data["costs"] == [
            {"status": "CONFIRMED", "currency": "RUB", "amount": "0.030000001", "calls": 2},
        ]
        metrics = (
            "observed_calls",
            "unknown_cost_calls",
            "pending_reservations",
            "unverified_attempts",
        )
        assert tuple(data[metric] for metric in metrics) == (3, 1, 1, 2)
        assert {
            line["kind"]: tuple(line[metric] for metric in metrics) for line in data["coverage"]
        } == {
            "DIALOGUE": (0, 0, 0, 0),
            "VISION": (2, 1, 1, 1),
            "EMBEDDING": (1, 0, 0, 1),
        }

        next_period = {"from": PERIOD["to"], "to": "2026-03-03T00:00:00Z"}
        response = await auth.client.get(path(), params=next_period)
        assert response.status_code == 200
        adjacent = response.json()
        assert tuple(adjacent[metric] for metric in metrics) == (1, 0, 1, 0)
        assert adjacent["costs"] == [
            {"status": "CONFIRMED", "currency": "RUB", "amount": "0.010000001", "calls": 1},
        ]

        response = await auth.client.get(path(business=BA2), params=PERIOD)
        assert response.status_code == 200
        other = response.json()
        assert other["business_id"] == str(BA2)
        assert tuple(other[metric] for metric in metrics) == (0, 0, 0, 0)
        assert other["costs"] == []
    finally:
        async with auth.migrator.begin() as connection:
            await clear_seed_owner_ai_usage(connection, workspace=A, business=BA, seed=seed)


@pytest.mark.integration
async def test_owner_ai_usage_http_counts_responses_without_price(portfolio_runtime_pg, auth):
    h = portfolio_runtime_pg
    cases = await record_owner_usage_response_cases(h)
    assert (await login(auth)).status_code == 200

    separate = cases["case_periods"]
    projections = (
        (BA, cases["response_period"], counts(), counts(1, 1), counts(1, 1)),
        (BA2, cases["period"], counts(), counts(pending=1, unverified=1), counts(unverified=1)),
        (BA2, separate["disabled"], counts(), counts(unverified=1), counts()),
        (BA2, separate["unknown"], counts(), counts(), counts(unverified=1)),
        (BA2, separate["pending"], counts(), counts(pending=1), counts()),
    )
    expected = [
        usage_payload(coverage, [], business=business) for business, _, *coverage in projections
    ]
    windows = [(business, period) for business, period, *_ in projections]
    assert await read_usage_twice(h, auth, cases, windows) == expected


@pytest.mark.integration
async def test_owner_ai_usage_http_requires_validated_token_details(portfolio_runtime_pg, auth):
    h = portfolio_runtime_pg
    cases = await record_owner_usage_detail_cases(h)
    assert (await login(auth)).status_code == 200

    windows = [(business, cases["period"]) for business in (BA, BA2)]
    reads = await read_usage_twice(h, auth, cases, windows)
    assert reads == [
        usage_payload((counts(), counts(1, 1), counts(1, 1)), [], business=BA),
        usage_payload((counts(), counts(unverified=1), counts(unverified=1)), [], business=BA2),
    ], cases["facts"]

    cost_case = await record_rejected_vision_with_cost(h)
    window = [(BA2, cost_case["case_periods"]["vision"])]
    assert await read_usage_twice(h, auth, cost_case, window) == [
        usage_payload(
            (counts(), counts(1), counts()),
            [{"status": "CONFIRMED", "currency": "RUB", "amount": "0.01", "calls": 1}],
            business=BA2,
        )
    ]


@pytest.mark.integration
async def test_owner_ai_usage_http_query_and_unavailable(auth):
    assert (await login(auth)).status_code == 200
    for params in (
        {},
        {**PERIOD, "from": "2026-03-01T00:00:00"},
        {**PERIOD, "from": "2026-02-29T00:00:00Z"},
        {**PERIOD, "from": "0001-01-01T00:00:00+01:00"},
        {**PERIOD, "from": "2026-03-01T00:00:00+00:60"},
        {**PERIOD, "from": PERIOD["to"]},
        {**PERIOD, "from": "2026-03-03T00:00:00Z"},
        {**PERIOD, "workspace_id": str(B)},
        [*PERIOD.items(), ("from", PERIOD["from"])],
    ):
        assert_error(await auth.client.get(path(), params=params), 422, "INVALID_REQUEST")

    # Use the real SQL boundary to make the data unavailable after readiness succeeded.
    function = "platform.owner_ai_usage(uuid,timestamptz,timestamptz)"
    async with auth.migrator.begin() as connection:
        await connection.execute(text(f"REVOKE EXECUTE ON FUNCTION {function} FROM asm_runtime"))
    try:
        assert_error(await auth.client.get(path(), params=PERIOD), 503, "UNAVAILABLE")
    finally:
        async with auth.migrator.begin() as connection:
            await connection.execute(text(f"GRANT EXECUTE ON FUNCTION {function} TO asm_runtime"))
    assert (await auth.client.get(path(), params=PERIOD)).status_code == 200
