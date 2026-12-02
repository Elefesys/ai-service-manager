"""Fiscal command and read boundaries with no provider or PostgreSQL calls."""

import hashlib
from contextlib import asynccontextmanager
from uuid import UUID

import httpx
import pytest
from asm.auth.crypto import csrf_value, new_token
from asm.auth.service import AuthService
from asm.fiscalization.database import FiscalEvidenceMismatch
from asm.foundation import Settings, create_app
from pydantic import SecretStr
from test_auth_contract import OfflineDatabase

UID = {
    name: str(UUID(int=index))
    for index, name in enumerate(
        (
            "workspace_id",
            "business_id",
            "conversation_id",
            "request_id",
            "session_id",
            "quote_id",
            "client_id",
            "order_id",
            "hold_id",
            "allocation_id",
            "receipt_id",
        ),
        start=1,
    )
}
SELECTION = {
    key: value
    for key, value in UID.items()
    if key not in ("hold_id", "allocation_id", "receipt_id")
}
REFERENCES = {key: UID[key] for key in ("quote_id", "client_id", "order_id", "hold_id")}
BUSINESS = "/api/v1/workspaces/{workspace_id}/businesses/{business_id}".format(**UID)
SESSION = BUSINESS + (
    "/intake/conversations/{conversation_id}/service-requests/{request_id}/sessions/{session_id}"
).format(**UID)
ROUTE = SESSION + "/fiscal-receipts"
TASKS_ROUTE = BUSINESS + "/fiscal-receipt-tasks"
COMMAND = ROUTE + "/" + UID["receipt_id"]
EVIDENCE = "test_" + "X" * 32
DIGEST = hashlib.sha256(EVIDENCE.encode("ascii")).hexdigest()


class FiscalUnit:
    def __init__(self):
        self.calls = []
        self.reject = False
        self.invalid_result = False

    async def fiscal_receipt_owner_command(self, selection, hold, receipt, key, action, payload):
        self.calls.append((selection, hold, receipt, key, action, payload))
        if self.reject:
            raise FiscalEvidenceMismatch(EVIDENCE)
        return {"id": str(receipt)}

    async def fiscal_receipts_owner(self, selection, hold):
        self.calls.append((selection, hold))
        result = {
            "items": [],
            "live_ready": False,
            "checkout_block_reason": "FISCAL_REQUISITE_REQUIRED",
            "refund_block_reason": None,
        }
        return result | ({"evidence_token": EVIDENCE} if self.invalid_result else {})

    async def fiscal_receipt_tasks_owner(self, business, cursor):
        self.calls.append((business, cursor))
        return {"items": [], "next_cursor": None}


@pytest.fixture
async def fiscal_client(monkeypatch):
    settings = Settings(
        environment="TEST",
        database_url=SecretStr("postgresql+psycopg://asm_runtime:unused@localhost/asm_test"),
    )
    token = new_token()
    unit = FiscalUnit()

    @asynccontextmanager
    async def workspace(_auth, cookie, workspace_id):
        assert cookie == token and workspace_id == UUID(UID["workspace_id"])
        yield unit

    monkeypatch.setattr(AuthService, "workspace", workspace)
    app = create_app(settings, OfflineDatabase())
    origin = settings.auth_origins[0]
    headers = {
        "Origin": origin,
        "X-CSRF-Token": csrf_value(token),
        "Idempotency-Key": "register-proof",
    }
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url=origin,
        ) as client,
    ):
        client.cookies.set(settings.auth_cookie_name, token)
        yield client, headers, unit


async def test_registered_evidence_reaches_only_the_scoped_owner_transaction_as_digest(
    fiscal_client,
):
    client, headers, unit = fiscal_client
    response = await client.post(
        COMMAND,
        headers=headers,
        json=REFERENCES | {"action": "REGISTER", "evidence_token": EVIDENCE},
    )
    assert response.status_code == 200 and response.json() == {"id": UID["receipt_id"]}
    assert response.headers["Cache-Control"] == "no-store"
    assert unit.calls == [
        (
            SELECTION,
            UUID(REFERENCES["hold_id"]),
            UUID(UID["receipt_id"]),
            "register-proof",
            "REGISTER",
            {"evidence_digest": DIGEST},
        )
    ]
    unit.reject = True
    denied = await client.post(
        COMMAND,
        headers=headers,
        json=REFERENCES | {"action": "DELIVER", "evidence_token": EVIDENCE},
    )
    assert denied.status_code == 409 and denied.json() == {"error": {"code": "EVIDENCE_MISMATCH"}}
    assert EVIDENCE not in denied.text and DIGEST not in denied.text
    assert denied.headers["Cache-Control"] == "no-store"


async def test_fiscal_command_requires_csrf_key_and_exact_action_shape(fiscal_client):
    client, headers, unit = fiscal_client
    no_csrf = {key: value for key, value in headers.items() if key != "X-CSRF-Token"}
    denied = await client.post(COMMAND, headers=no_csrf, json=REFERENCES | {"action": "WAIT"})
    assert denied.status_code == 403 and denied.json() == {"error": {"code": "CSRF_REJECTED"}}
    no_key = {key: value for key, value in headers.items() if key != "Idempotency-Key"}
    response = await client.post(COMMAND, headers=no_key, json=REFERENCES | {"action": "WAIT"})
    assert response.status_code == 422 and response.json() == {"error": {"code": "INVALID_INPUT"}}

    for fields in (
        {"action": "REGISTER"},
        {"action": "REGISTER", "evidence_token": "arbitrary"},
        {"action": "DELIVER", "evidence_token": None},
        {"action": "FAIL", "error_code": "arbitrary"},
        {"action": "WAIT", "evidence_token": EVIDENCE},
        {"action": "SERVICE_PERFORMED", "source_movement_id": UID["receipt_id"]},
        {"action": "REGISTER", "evidence_token": EVIDENCE, "error_code": "TEST_PROCEDURE_FAILED"},
    ):
        invalid = await client.post(COMMAND, headers=headers, json=REFERENCES | fields)
        assert invalid.status_code == 422 and invalid.json() == {"error": {"code": "INVALID_INPUT"}}
        assert EVIDENCE not in invalid.text and DIGEST not in invalid.text
    assert unit.calls == []


async def test_fiscal_reads_hide_attestation_fields_and_reuse_historical_scope_query(fiscal_client):
    client, _headers, unit = fiscal_client
    received = await client.get(ROUTE, params=REFERENCES)
    assert received.status_code == 200 and received.headers["Cache-Control"] == "no-store"
    assert received.json() == {
        "items": [],
        "live_ready": False,
        "checkout_block_reason": "FISCAL_REQUISITE_REQUIRED",
        "refund_block_reason": None,
    }
    tasks = await client.get(TASKS_ROUTE, params={"cursor": UID["receipt_id"]})
    assert tasks.status_code == 200 and tasks.json() == {"items": [], "next_cursor": None}
    assert unit.calls == [
        (SELECTION, UUID(REFERENCES["hold_id"])),
        (UUID(UID["business_id"]), UUID(UID["receipt_id"])),
    ]
    unit.invalid_result = True
    closed = await client.get(ROUTE, params=REFERENCES)
    assert closed.status_code == 503 and closed.json() == {"error": {"code": "UNAVAILABLE"}}
    assert EVIDENCE not in closed.text and DIGEST not in closed.text
