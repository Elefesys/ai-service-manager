"""C0-M11.1B-03. Run explicitly on a disposable TEST database.

The client withdrew, then requested a new price. Move a second real withdrawal
across the two OWNER API calls. Stop before any quote delivery worker executes.
"""

from uuid import UUID

import pytest
import test_m11_client_request_withdrawal_postgres as b2
from m11_a1 import approval_pg as approval_pg
from m11_a1 import assessment_pg as assessment_pg
from m11_a1 import auth as auth
from m11_a1 import db as db
from m11_a1 import intake_pg as intake_pg
from m11_a1 import portfolio_runtime_pg as portfolio_runtime_pg
from m11_a1 import pricing_pg as pricing_pg
from m11_a1 import scheduling_pg as scheduling_pg
from m11_a1 import search_pg as search_pg
from m11_a1 import seeded as seeded
from m11_a1 import service_request_pg as service_request_pg

pytestmark = pytest.mark.integration


@pytest.mark.parametrize("when", ["none", "after-open", "before-open", "before-save"])
async def test_second_withdrawal(scheduling_pg, auth, when):
    h = scheduling_pg
    url, original, token, worker, model = await b2.pending(h, auth)
    request = UUID(original["request_id"])
    fact = await b2.withdraw_before_revision(h, auth, url, original, token)
    message, claim = await b2.new_revision_input(h, b2.REPRICE)
    model.values = {"approximate_size": "2,8 см"}
    model.correction = True
    await b2.run_turn(h, worker, claim)
    print(
        "C0_CHECK",
        when,
        "request",
        request,
        "r1",
        original["approval_id"],
        "r2 source",
        message,
        flush=True,
    )

    async def cancel():
        # Check the committed Inbox result before the next AI turn.
        inbound, _ = await b2.new_revision_input(h, "Отзываю заявку.")
        assert str(inbound) not in (str(message), str(fact["message"]))
        recognized = await b2.scalar(
            h,
            """
          SELECT i.client_withdrawal_complete AND i.status='PROCESSED'
            AND i.result_code='PROCESSED' AND i.received_at>p.received_at
            AND m.direction='INBOUND' AND m.occurred_at>r.occurred_at
            AND m.text='Отзываю заявку.' AND m.version=1
          FROM app.messages m JOIN app.messages r USING(workspace_id,conversation_id,connection_id)
          JOIN platform.inbox_events i ON (i.workspace_id,i.message_id)=(m.workspace_id,m.id)
          JOIN platform.inbox_events p ON (p.workspace_id,p.message_id)=(r.workspace_id,r.id)
          WHERE m.workspace_id=:w AND m.conversation_id=:c AND m.id=:m AND r.id=:r""",
            w=b2.A,
            c=UUID(original["conversation_id"]),
            m=inbound,
            r=message,
        )
        assert recognized is True
        print("C0_CHECK", when, "later withdrawal PROCESSED", inbound, flush=True)

    if when == "before-save":
        await cancel()
    assert await b2.save_revision_source(h, auth, original, token, message) == "2"
    assert (await b2.owner_get(auth, url + "/" + original["approval_id"]))["status"] == "STALE"
    await b2.no_commercial_effect(h)
    if when == "before-open":
        await cancel()
    response = await auth.client.post(url, headers=token, json={"expected_revision": "2"})
    view = response.json()
    print(
        "C0_CHECK",
        when,
        "open",
        response.status_code,
        view.get("status"),
        view.get("approval_id"),
        view.get("error"),
        flush=True,
    )
    if response.status_code == 409:
        assert when in {"before-open", "before-save"} and view["error"]["code"] == "STALE_STATE"
        assert await b2.withdrawal_fact(h, original["approval_id"]) == fact
        await b2.no_commercial_effect(h)
        return
    assert response.status_code == 200 and view["status"] == "PENDING" and view["can_resolve"]
    assert view["request_id"] == str(request) and view["request_revision"] == "2"
    assert view["approval_id"] != original["approval_id"]
    target = url + "/" + view["approval_id"]
    if when == "after-open":
        await cancel()
    current = await b2.owner_get(auth, target)
    decision = await auth.client.post(target, headers=token, json=b2.CONFIRM)
    effects = await b2.scalar(
        h,
        """SELECT jsonb_build_array(
        (SELECT count(*) FROM app.owner_decisions WHERE workspace_id=:w AND approval_id=:a),
        (SELECT count(*) FROM app.quotes WHERE workspace_id=:w AND request_id=:r AND request_revision=2),
        (SELECT count(*) FROM app.quotes q JOIN platform.quote_delivery_intents d
            ON (d.workspace_id,d.quote_id)=(q.workspace_id,q.id)
          JOIN app.outbox_events o ON (o.workspace_id,o.id)=(d.workspace_id,d.outbox_id)
          WHERE q.workspace_id=:w AND q.request_id=:r AND q.request_revision=2 AND o.kind='SEND_QUOTE_TEXT'))""",
        w=b2.A,
        r=request,
        a=UUID(view["approval_id"]),
    )
    print(
        "C0_CHECK",
        when,
        current["status"],
        current["can_resolve"],
        "decision",
        decision.status_code,
        decision.json().get("status"),
        decision.json().get("error"),
        "decisions/quotes/outbox",
        effects,
        flush=True,
    )
    assert await b2.withdrawal_fact(h, original["approval_id"]) == fact
    if when == "none":
        assert decision.status_code == 200 and decision.json()["status"] == "APPROVED"
        assert effects == [1, 1, 1]
    else:
        assert decision.status_code == 409 and decision.json()["error"]["code"] == "STALE_STATE"
        assert when == "after-open" and current["status"] == "STALE" and not current["can_resolve"]
        await b2.no_commercial_effect(h)


async def test_withdrawal_before_first_card(scheduling_pg, auth):
    h = scheduling_pg
    await b2.publish(h, b2.contract())
    token = await b2.sign_in(auth)
    cid, _, _, _, request = await b2.draft_for_size(h, auth, token, "20 mm", telegram=True)
    url = b2.endpoint(cid, request)
    inbound, _ = await b2.new_revision_input(h, "Отзываю заявку.")
    # The first draft exists, but its owner has never requested an approval.
    assert await b2.scalar(
        h,
        """
        SELECT i.client_withdrawal_complete AND i.status='PROCESSED' AND i.result_code='PROCESSED'
          AND m.direction='INBOUND' AND m.version=1 AND m.occurred_at>d.created_at
          AND NOT EXISTS (SELECT 1 FROM app.approval_requests a
              WHERE (a.workspace_id,a.request_id)=(d.workspace_id,d.id))
        FROM app.service_requests d JOIN app.messages m USING(workspace_id,conversation_id)
        JOIN platform.inbox_events i ON (i.workspace_id,i.message_id)=(m.workspace_id,m.id)
        WHERE d.workspace_id=:w AND d.id=:r AND m.id=:m AND d.revision=1""",
        w=b2.A,
        r=UUID(str(request)),
        m=inbound,
    )
    await b2.no_commercial_effect(h)
    opened = await auth.client.post(url, headers=token, json={"expected_revision": "1"})
    print(
        "C0_CHECK",
        "first",
        request,
        "withdrawn",
        inbound,
        "open",
        opened.status_code,
        opened.json().get("status"),
        flush=True,
    )
    if opened.status_code == 200:
        card = opened.json()
        assert card["request_id"] == str(request) and card["can_resolve"]
        result = await auth.client.post(
            url + "/" + card["approval_id"], headers=token, json=b2.CONFIRM
        )
        issued = await b2.scalar(
            h,
            """
            SELECT jsonb_agg(jsonb_build_array(q.id,o.id,o.status)) FROM app.quotes q
            JOIN platform.quote_delivery_intents d ON (d.workspace_id,d.quote_id)=(q.workspace_id,q.id)
            JOIN app.outbox_events o ON (o.workspace_id,o.id)=(d.workspace_id,d.outbox_id)
            WHERE q.workspace_id=:w AND q.request_id=:r AND q.request_revision=1 AND o.kind='SEND_QUOTE_TEXT'""",
            w=b2.A,
            r=UUID(str(request)),
        )
        print(
            "C0_CHECK",
            "first",
            card["approval_id"],
            "decision",
            result.status_code,
            result.json().get("status"),
            "quote/outbox",
            issued,
            flush=True,
        )
    assert opened.status_code == 409 and opened.json()["error"]["code"] == "STALE_STATE"
    await b2.no_commercial_effect(h)
