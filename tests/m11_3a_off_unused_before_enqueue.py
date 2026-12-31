"""G1: the same pre-enqueue takeover on a new Telegram connection before Native Context setup."""

from contextlib import aclosing

import m5_knowledge_search_fixtures as setup
import m11_1b_fixtures as journey_fixtures
import m11_3a_stale_before_enqueue as check
import pytest
from m8_payment_obligation_fixtures import fixed_price, terms
from m11_3a_g1 import control_body, owner_command, prefix, report
from m11_a1 import approval_pg as approval_pg
from m11_a1 import assessment_pg as assessment_pg
from m11_a1 import auth as auth
from m11_a1 import db as db
from m11_a1 import intake_pg as intake_pg
from m11_a1 import portfolio_runtime_pg as portfolio_runtime_pg
from m11_a1 import pricing_pg as pricing_pg
from m11_a1 import scheduling_pg as scheduling_pg
from m11_a1 import seeded as seeded
from m11_a1 import service_request_pg as service_request_pg
from test_m6_owner_decisions_postgres import owner_get

pytestmark = pytest.mark.integration


@pytest.fixture
async def search_pg(seeded, tmp_path, monkeypatch):
    # The fixture normally enables two connections. Only configure the unrelated
    # controlled one. Leave the new Telegram connection at its database default.
    enable_policy = setup.policy

    async def configure_controlled(h, connection):
        if connection != h.telegram_connection:
            return await enable_policy(h, connection)

    async with aclosing(setup.search_pg.__wrapped__(seeded, tmp_path)) as initial:
        with monkeypatch.context() as config:
            config.setattr(setup, "policy", configure_controlled)
            h = await anext(initial)
        yield h


async def resume_before_setup(owner, token, cid):
    path = prefix(cid)
    view = await owner_get(owner, path + "/human-context")
    assert view["policy"] == "OFF_UNUSED" and view["control_mode"] == "HUMAN"
    receipt = await owner_command(owner, token, path + "/resume", control_body(view))
    assert receipt["accepted_mode"] == "AI" and int(receipt["accepted_generation"]) == 2
    report("C0_initial", policy=view["policy"], conversation=cid, receipt=receipt["receipt_id"])
    return receipt


def before_setup(h, auth, monkeypatch):
    monkeypatch.setattr(journey_fixtures, "resume", resume_before_setup)
    return journey_fixtures.journey(
        h, auth, monkeypatch, terms("NONE", fixed_price(400_000)), paid=False
    )


@pytest.mark.parametrize("at_takeover", ["claimed", "ready"])
async def test_off_unused_takeover(scheduling_pg, auth, monkeypatch, at_takeover):
    # Share the exact actions, scheduler and assertions with the original C0 test.
    monkeypatch.setattr(check, "open_case", before_setup)
    await check.test_takeover_before_enqueue(scheduling_pg, auth, monkeypatch, at_takeover)
