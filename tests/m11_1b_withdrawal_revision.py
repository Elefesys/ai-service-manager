"""C0-M11.1B-02. Run explicitly on a disposable TEST database.

Compare two identical changes of size, with and without a prior client withdrawal.
Exercise Telegram intake and the owner API using the M6 integration fixtures.
"""

import asyncio
from uuid import UUID, uuid4

import pytest
from m11_a1 import (
    approval_pg as approval_pg,
)
from m11_a1 import (
    assessment_pg as assessment_pg,
)
from m11_a1 import (
    auth as auth,
)
from m11_a1 import (
    db as db,
)
from m11_a1 import (
    intake_pg as intake_pg,
)
from m11_a1 import (
    portfolio_runtime_pg as portfolio_runtime_pg,
)
from m11_a1 import (
    pricing_pg as pricing_pg,
)
from m11_a1 import (
    scheduling_pg as scheduling_pg,
)
from m11_a1 import (
    search_pg as search_pg,
)
from m11_a1 import (
    seeded as seeded,
)
from m11_a1 import (
    service_request_pg as service_request_pg,
)
from test_m4_delivery_postgres import run_turn
from test_m6_service_requests_api_postgres import route
from test_m6_service_requests_postgres import revise_body
from test_m11_client_request_withdrawal_postgres import (
    CONFIRM,
    consumer,
    no_commercial_effect,
    owner_get,
    pending,
    process,
    scalar,
    summary,
    telegram_inbox,
    tg_reply,
    turn_id,
    withdrawal_fact,
)

pytestmark = pytest.mark.integration


@pytest.mark.parametrize("withdraw", [False, True], ids=["control", "after-withdrawal"])
async def test_new_revision(scheduling_pg, auth, withdraw):
    h = scheduling_pg
    url, card, token, worker, model = await pending(h, auth)
    cid, rid = UUID(card["conversation_id"]), card["request_id"]
    assert card["can_resolve"] and card["request_revision"] == "1"
    old = url + "/" + card["approval_id"]
    print(
        "C0_CHECK",
        "prior_withdrawal",
        withdraw,
        "request",
        rid,
        "r1",
        card["approval_id"],
        flush=True,
    )
    await no_commercial_effect(h)

    async def inbound(msg, n):
        await asyncio.sleep(1.05)  # Distinct Telegram seconds.
        event = tg_reply(h, msg)
        event["update_id"] = 900000 + n
        event["business_message"]["message_id"] = 800000 + n
        reply = await process(h, await telegram_inbox(h, event))
        assert reply.code == "PROCESSED"
        return reply.message_id, await consumer(h, await turn_id(h, reply.message_id))

    if withdraw:
        _, claim = await inbound("Отзываю заявку.", 1)
        assert await h.kernel.enqueue_ai(claim) is None
        assert (await owner_get(auth, old))["status"] == "STALE"
        rejected = await auth.client.post(old, headers=token, json=CONFIRM)
        assert rejected.status_code == 409 and rejected.json()["error"]["code"] == "STALE_STATE"
        fact = await withdrawal_fact(h, card["approval_id"])
        assert fact["revision"] == 1

    source_id, claim = await inbound(
        "Хочу продолжить работу по этой заявке. Исправляю размер на 28 mm, прошу рассчитать новую цену.",
        2,
    )
    if withdraw:
        assert await scalar(
            h,
            """SELECT m.occurred_at > a.client_withdrawn_at AND m.direction='INBOUND'
                AND m.id <> a.client_withdrawal_message_id
            FROM app.messages m JOIN app.approval_requests a ON
            (m.workspace_id,m.conversation_id)=(a.workspace_id,a.conversation_id)
            WHERE m.workspace_id=:w AND m.id=:m AND a.id=:a""",
            w=UUID(card["workspace_id"]),
            m=source_id,
            a=card["approval_id"],
        )
    model.values = {"approximate_size": "28 mm"}
    model.correction = True
    await run_turn(h, worker, claim)
    projection = await summary(h, cid)
    draft = (await auth.client.get(route(cid), params={"request_id": rid})).json()
    body = revise_body(projection, draft, "approximate_size")
    assert str(body["source"]["message_id"]) == str(source_id)
    changed = await auth.client.patch(
        f"{route(cid)}/{rid}", headers=token | {"Idempotency-Key": str(uuid4())}, json=body
    )
    assert (changed.status_code, changed.json()) == (200, {"request_id": rid})
    current = (await auth.client.get(route(cid), params={"request_id": rid})).json()
    assert current["revision"] == "2"
    assert (await owner_get(auth, old))["status"] == "STALE"
    print(
        "C0_CHECK",
        withdraw,
        "patch",
        changed.status_code,
        "r2",
        current["revision"],
        "source",
        source_id,
        flush=True,
    )
    fresh = await auth.client.post(url, headers=token, json={"expected_revision": "2"})
    view = fresh.json()
    print(
        "C0_CHECK",
        withdraw,
        "r2 open",
        fresh.status_code,
        view.get("status"),
        view.get("approval_id"),
        view.get("error"),
        flush=True,
    )
    if withdraw:
        assert await withdrawal_fact(h, card["approval_id"]) == fact
    stale = await auth.client.post(old, headers=token, json=CONFIRM)
    assert stale.status_code == 409 and stale.json()["error"]["code"] == "STALE_STATE"
    await no_commercial_effect(h)
    assert fresh.status_code == 200 and view["status"] == "PENDING", (
        "A new client source and a saved revision must allow a fresh owner decision"
    )
    assert view["approval_id"] != card["approval_id"] and view["request_revision"] == "2"
    assert not view["decision"]
