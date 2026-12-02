"""Fiscal authority and evidence binding through the real owner API."""

import json
from datetime import datetime, timedelta
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import pytest
from asm.messaging.worker import Worker
from m7_scheduling_fixtures import ZONE
from m8_fiscal_fixtures import issue_fiscal_evidence, seed_fiscal_profile
from m8_payment_checkout_fixtures import PaymentWire, accept_work
from m8_payment_obligation_fixtures import accept_terms, endpoint, fixed_price, hold_work
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from test_m3_1_native_context_postgres import scalar
from test_m7_scheduling_holds_postgres import command_http, owner_get
from test_m8_manual_payment_api_postgres import command_id
from test_m8_paid_hold_postgres import pair_drain
from test_m8_payment_checkout_postgres import modify
from test_m8_payment_obligation_postgres import forbidden
from test_m8_payment_reconciliation_postgres import approval_pg as approval_pg
from test_m8_payment_reconciliation_postgres import assessment_pg as assessment_pg
from test_m8_payment_reconciliation_postgres import auth as auth
from test_m8_payment_reconciliation_postgres import db as db
from test_m8_payment_reconciliation_postgres import intake_pg as intake_pg
from test_m8_payment_reconciliation_postgres import portfolio_runtime_pg as portfolio_runtime_pg
from test_m8_payment_reconciliation_postgres import pricing_pg as pricing_pg
from test_m8_payment_reconciliation_postgres import scheduling_pg as scheduling_pg
from test_m8_payment_reconciliation_postgres import search_pg as search_pg
from test_m8_payment_reconciliation_postgres import seeded as seeded
from test_m8_payment_reconciliation_postgres import service_request_pg as service_request_pg
from test_m8_payment_reconciliation_r1_postgres import effects
from test_tenancy_postgres import BA, BA2, BB, UA, A, B, raw_context

pytestmark = pytest.mark.integration


def fiscal_endpoint(work, hold):
    payment_route, references = endpoint(work, hold.hold_id)
    return payment_route.removesuffix("payment-obligation") + "fiscal-receipts", references


async def receipt_for(auth, work, hold):
    route, references = fiscal_endpoint(work, hold)
    result = await owner_get(auth, route + "?" + urlencode(references))
    assert result["live_ready"] is False
    (receipt,) = result["items"]
    return receipt


async def test_proof_cannot_move_across_receipts_stages_or_owner_scope(scheduling_pg, auth):
    h = scheduling_pg
    await seed_fiscal_profile(h, requires_delivery=True)
    owner, a = await accept_work(h, auth)
    b = await accept_terms(h, auth, owner, "FIXED_DEPOSIT", fixed_price(400_000), amount=50_000)
    assert a.selection.client_id != b.selection.client_id
    day = datetime.now(ZoneInfo(ZONE)).date() + timedelta(days=1)
    hold_a = await hold_work(h, a, day, "fiscal-proof-a")
    hold_b = await hold_work(h, b, day + timedelta(days=1), "fiscal-proof-b")
    for work, hold, key in ((a, hold_a, "cash-a"), (b, hold_b, "cash-b")):
        await command_id(
            auth,
            owner,
            work,
            hold.hold_id,
            "payment-receipts",
            key,
            method="CASH",
            amount_minor=50_000,
            reason="Синтетическое поступление",
            acknowledge_online_risk=False,
        )
    assert len(await pair_drain(h, Worker(h.kernel, PaymentWire(), fiscal_receipts=True))) == 2
    initial_effects = await effects(h)
    receipt_a = await receipt_for(auth, a, hold_a)
    receipt_b = await receipt_for(auth, b, hold_b)
    assert receipt_a["status"] == receipt_b["status"] == "REQUIRED"
    assert receipt_a["id"] != receipt_b["id"]
    a_registration = await issue_fiscal_evidence(h, receipt_a["id"], "REGISTRATION")
    b_registration = await issue_fiscal_evidence(h, receipt_b["id"], "REGISTRATION")
    path_a, refs_a = fiscal_endpoint(a, hold_a)
    path_b, refs_b = fiscal_endpoint(b, hold_b)
    action_a = path_a + "/" + receipt_a["id"]
    action_b = path_b + "/" + receipt_b["id"]

    async def command(path, refs, key, action, evidence):
        return await command_http(
            auth, owner, path, key, refs | {"action": action, "evidence_token": evidence}
        )

    for path, refs, evidence in (
        (action_a, refs_a, b_registration),
        (action_b, refs_b, a_registration),
    ):
        denied = await command(path, refs, "wrong-evidence", "REGISTER", evidence)
        forbidden(denied, 409, "EVIDENCE_MISMATCH")
        assert evidence not in denied.text
    assert await receipt_for(auth, a, hold_a) == receipt_a
    assert await receipt_for(auth, b, hold_b) == receipt_b

    for path, refs, status, code in (
        (action_a.replace(f"/{BA}/", f"/{BA2}/"), refs_a, 404, "NOT_FOUND"),
        (
            action_a.replace(f"/{A}/businesses/{BA}/", f"/{B}/businesses/{BB}/"),
            refs_a,
            403,
            "ACCESS_DENIED",
        ),
        (action_a, refs_a | {"client_id": b.selection.client_id}, 404, "NOT_FOUND"),
        (path_b + "/" + receipt_a["id"], refs_b, 404, "NOT_FOUND"),
    ):
        forbidden(
            await command(path, refs, "wrong-scope", "REGISTER", a_registration), status, code
        )
    task_path = f"/api/v1/workspaces/{A}/businesses/{BA}/fiscal-receipt-tasks"
    tasks = (await owner_get(auth, task_path))["items"]
    assert {row["id"] for row in tasks} == {receipt_a["id"], receipt_b["id"]}
    assert (await owner_get(auth, task_path.replace(f"/{BA}/", f"/{BA2}/")))["items"] == []
    forbidden(
        await auth.client.get(
            task_path.replace(f"/{A}/businesses/{BA}/", f"/{B}/businesses/{BB}/")
        ),
        403,
        "ACCESS_DENIED",
    )
    forbidden(
        await auth.client.get(path_a, params=refs_a | {"client_id": b.selection.client_id}),
        404,
        "NOT_FOUND",
    )

    registered = await command(action_a, refs_a, "register-a", "REGISTER", a_registration)
    assert registered.status_code == 200 and registered.json() == {"id": receipt_a["id"]}
    current = await receipt_for(auth, a, hold_a)
    assert current["status"] == "REGISTERED" and current["registered_by"] == str(UA)
    assert current["registered_at"] is not None and current["delivered_at"] is None
    forbidden(
        await command(
            path_b + "/" + receipt_a["id"], refs_b, "register-a", "REGISTER", a_registration
        ),
        404,
        "NOT_FOUND",
    )
    a_delivery = await issue_fiscal_evidence(h, receipt_a["id"], "DELIVERY")
    forbidden(
        await command(action_b, refs_b, "proof-already-used", "REGISTER", a_registration),
        409,
        "EVIDENCE_MISMATCH",
    )
    forbidden(
        await command(action_a, refs_a, "wrong-stage", "DELIVER", a_registration),
        409,
        "EVIDENCE_MISMATCH",
    )

    set_role = "UPDATE platform.workspace_memberships SET role=:role WHERE (workspace_id,user_account_id)=(:ws,:owner)"
    await modify(h, set_role, role="ADMIN", ws=A, owner=UA)
    try:
        forbidden(await auth.client.get(path_a, params=refs_a), 403, "ACCESS_DENIED")
        forbidden(await auth.client.get(task_path), 403, "ACCESS_DENIED")
        forbidden(
            await command(action_a, refs_a, "register-a", "REGISTER", a_registration),
            403,
            "ACCESS_DENIED",
        )
        forbidden(
            await command(action_a, refs_a, "deliver-a", "DELIVER", a_delivery),
            403,
            "ACCESS_DENIED",
        )
    finally:
        await modify(h, set_role, role="OWNER", ws=A, owner=UA)
    assert await receipt_for(auth, a, hold_a) == current

    done = await command(action_a, refs_a, "deliver-a", "DELIVER", a_delivery)
    await h.runtime.engine.dispose()
    restarted = await command(action_a, refs_a, "deliver-a", "DELIVER", a_delivery)
    assert done.status_code == restarted.status_code == 200
    assert done.json() == restarted.json() == {"id": receipt_a["id"]}
    saved = await receipt_for(auth, a, hold_a)
    assert saved["status"] == "DELIVERED" and saved["delivered_by"] == str(UA)
    assert saved["registered_at"] == current["registered_at"] and saved["delivered_at"] is not None
    assert await receipt_for(auth, b, hold_b) == receipt_b
    assert [row["id"] for row in (await owner_get(auth, task_path))["items"]] == [receipt_b["id"]]
    assert await effects(h) == initial_effects
    assert await scalar(h, "SELECT count(*) FROM platform.fiscal_receipt_evidence") == 3
    assert await scalar(h, "SELECT count(*) FROM platform.fiscal_receipt_commands") == 2
    with pytest.raises(DBAPIError) as error:
        async with h.runtime.engine.begin() as connection:
            await raw_context(connection, workspace=A, actor=UA)
            await connection.execute(
                text("SELECT evidence_digest FROM platform.fiscal_receipt_evidence")
            )
    assert error.value.orig.sqlstate == "42501"
    print(
        "M8.3",
        json.dumps(
            {
                "case": "evidence-and-owner-scope",
                "a_receipt": receipt_a["id"],
                "b_receipt": receipt_b["id"],
                "a_status": saved["status"],
                "b_status": receipt_b["status"],
                "b_task": receipt_b["id"],
                "foreign_workspace_http": 403,
                "foreign_business_http": 404,
                "foreign_client_http": 404,
                "revoked_owner_http": 403,
                "wrong_evidence_http": 409,
                "recorded_commands": 2,
                "new_appointments": 0,
                "new_messages": 0,
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
