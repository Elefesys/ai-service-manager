"""M10.1A-R1 uses the stored task deadline in the authenticated owner projection."""

from datetime import UTC, timedelta
from uuid import UUID

import pytest
from m9_client_question_followup_fixtures import goal as question_goal
from m9_client_question_followup_fixtures import reach
from test_m2_1_schema_postgres import _migrate
from test_m3_1_native_context_postgres import scalar
from test_m6_owner_decisions_postgres import owner_get
from test_m9_appointment_reminder_postgres import approval_pg as approval_pg
from test_m9_appointment_reminder_postgres import assessment_pg as assessment_pg
from test_m9_appointment_reminder_postgres import auth as auth
from test_m9_appointment_reminder_postgres import db as db
from test_m9_appointment_reminder_postgres import (
    execute,
    reach_due,
    reminder,
)
from test_m9_appointment_reminder_postgres import intake_pg as intake_pg
from test_m9_appointment_reminder_postgres import portfolio_runtime_pg as portfolio_runtime_pg
from test_m9_appointment_reminder_postgres import pricing_pg as pricing_pg
from test_m9_appointment_reminder_postgres import scheduling_pg as scheduling_pg
from test_m9_appointment_reminder_postgres import search_pg as search_pg
from test_m9_appointment_reminder_postgres import seeded as seeded
from test_m9_appointment_reminder_postgres import service_request_pg as service_request_pg
from test_m9_client_question_followup_postgres import TASKS, two_closed_tasks
from test_m9_payment_hold_warning_postgres import (
    at,
    checkout_case,
    closed_window_task,
    discover,
    domain,
    enable,
    shop,
    tasks_url,
)
from test_tenancy_postgres import BA, BA2, BB, UA, A, B

pytestmark = pytest.mark.integration
EXPIRY = "?include_expiry=true"


def expiry_wire(row):
    return row["expires_at"].astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


async def test_m10_populated_0050_upgrade_retains_owner_task_expiry(scheduling_pg, auth):
    h = scheduling_pg
    anonymous = await auth.client.get(TASKS + EXPIRY)
    assert anonymous.status_code == 401

    await _migrate("downgrade", "0050")
    try:
        legacy = await two_closed_tasks(h, auth)
        default = await auth.client.get(TASKS)
        assert default.status_code == 200 and default.json() == {"items": legacy}

        by_kind = {item["kind"]: item for item in legacy}
        appointment_id = UUID(by_kind["APPOINTMENT"]["appointment_id"])
        appointment = dict(await reminder(h, appointment_id))
        question = dict(
            await question_goal(h, UUID(by_kind["DATE_QUESTION"]["question_outbox_id"]))
        )
        visit_start = await scalar(
            h, "SELECT visit_start FROM app.appointments WHERE id=:id", id=appointment_id
        )
        assert appointment["expires_at"] < visit_start

        await _migrate("upgrade", "0051")
        profile = await scalar(h, "SELECT platform.owner_reminder_task_expiry_schema_profile()")
        assert profile["schema_revision"] == "0051" and profile["valid"]
        before = await auth.client.get(TASKS)
        explicit_legacy = await auth.client.get(TASKS + "?include_expiry=false")
        assert before.status_code == explicit_legacy.status_code == 200
        assert before.content == explicit_legacy.content == default.content

        expiry_by_kind = {"APPOINTMENT": appointment, "DATE_QUESTION": question}
        expanded = [
            item | {"expires_at": expiry_wire(expiry_by_kind[item["kind"]])} for item in legacy
        ]
        assert (await owner_get(auth, TASKS + EXPIRY))["items"] == expanded
    finally:
        await _migrate("upgrade", "0054")

    await h.runtime.check()
    assert (await owner_get(auth, TASKS + EXPIRY))["items"] == expanded
    assert (await owner_get(auth, TASKS.replace(str(BA), str(BA2)) + EXPIRY))["items"] == []
    foreign = await auth.client.get(
        f"/api/v1/workspaces/{B}/businesses/{BB}/reminder-tasks{EXPIRY}"
    )
    assert (foreign.status_code, foreign.json()) == (403, {"error": {"code": "ACCESS_DENIED"}})

    for query in ("?include_expiry=maybe", EXPIRY + "&include_expiry=false", "?extra=true"):
        invalid = await auth.client.get(TASKS + query)
        assert (invalid.status_code, invalid.json()) == (
            422,
            {"error": {"code": "INVALID_REQUEST"}},
        )

    async with reach(h, question, now=question["expires_at"], wake=False):
        assert (await owner_get(auth, TASKS + EXPIRY))["items"] == [
            item for item in expanded if item["kind"] == "APPOINTMENT"
        ]
    async with reach_due(
        h, appointment, at=appointment["expires_at"] - timedelta(microseconds=1), ready=False
    ):
        assert (
            by_kind["APPOINTMENT"] | {"expires_at": expiry_wire(appointment)}
            in (await owner_get(auth, TASKS + EXPIRY))["items"]
        )
    async with reach_due(h, appointment, at=appointment["expires_at"], ready=False):
        assert (await owner_get(auth, TASKS + EXPIRY))["items"] == [
            item for item in expanded if item["kind"] == "DATE_QUESTION"
        ]
    assert dict(await reminder(h, appointment_id)) == appointment
    assert dict(await question_goal(h, question["question_outbox_id"])) == question

    await execute(
        h,
        "UPDATE platform.workspace_memberships SET status='REVOKED' WHERE workspace_id=:ws AND user_account_id=:actor",
        ws=A,
        actor=UA,
    )
    denied = await auth.client.get(TASKS + EXPIRY)
    assert (denied.status_code, denied.json()) == (403, {"error": {"code": "ACCESS_DENIED"}})


async def test_m10_payment_warning_expires_with_original_hold(scheduling_pg, auth):
    h = scheduling_pg
    async with checkout_case(h, auth) as case:
        await enable(h)
        planned = await discover(h, case)
        async with at(h, planned["due_at"]):
            task = await closed_window_task(h, auth, case, planned)
            path = tasks_url(case)
            assert planned["expires_at"] == case.hold.expires_at
            facts = (await domain(h), shop(case), case.wire.probes, case.wire.sends())
            expected = task | {"expires_at": expiry_wire(planned)}
            assert (await owner_get(auth, path + EXPIRY))["items"] == [expected]
            assert (await owner_get(auth, path + "?include_expiry=false"))["items"] == [task]
        async with at(h, planned["expires_at"]):
            assert (await owner_get(auth, path + EXPIRY))["items"] == []
            assert (await owner_get(auth, path))["items"] == []
        assert (await domain(h), shop(case), case.wire.probes, case.wire.sends()) == facts
