"""Run M11.1B on the owned TEST database with pytest -x, in acceptance order."""

import json
from datetime import datetime, timedelta

import m11_a1
import pytest
from asm.ai.contracts import AdapterResponse, validate_conversation_result
from m8_payment_obligation_fixtures import fixed_price, terms
from m11_1b_fixtures import (
    choose_time,
    drain_owner_wait,
    journey,
    no_deposit_visit,
    owner_browser,
    paid_visit,
    photo_request,
    record,
    show_booking,
    verify_reminder,
)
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
from m11_a1_fixtures import counts, drain, reminder_clock, reply
from test_m2_1_postgres import query
from test_m3_1_provenance_postgres import raw
from test_m6_agent_intents_postgres import FLOWER
from test_m6_owner_decisions_postgres import owner_get
from test_m6_pricing_postgres import MANUAL, formula_price
from test_m6_quote_delivery_postgres import delivery
from test_m9_owner_decision_wait_postgres import wait
from test_tenancy_postgres import BA, A

pytestmark = pytest.mark.integration
DURATION = {
    "mode": "CONFIGURED_RULE",
    "minutes": None,
    "rule_note": None,
    "size_rule": {"threshold_mm": 20, "at_or_below_minutes": 90, "above_minutes": 120},
}
WITHDRAWAL = "Я передумал. Отзываю заявку на эту татуировку. Пожалуйста, не записывайте меня."


class WithdrawalModel(m11_a1.A1Model):
    async def complete(self, request):
        # A supported handoff result conveys the actual client's intent without
        # assuming that a cancellation, send or other effect has happened.
        if not any(
            inbound.get("text") == WITHDRAWAL
            for message in request.request.messages
            if message.role == "user"
            for inbound in json.loads(message.text).get("current", [])
        ):
            return await super().complete(request)
        result = {
            "kind": "handoff",
            "text": None,
            "reason": "CLIENT_WITHDRAWAL",
            "intake": {
                "service_id": None,
                "category": "FAQ_ONLY",
                "switch_request": False,
                "facts": [],
            },
        }
        self.answer = validate_conversation_result(request.config, result)
        self.requests.append(request)
        record(
            "withdrawal_model",
            result=result["kind"],
            reason=result["reason"],
            prompt=request.config.prompt_revision,
        )
        return AdapterResponse(kind="OUTPUT", output_json=json.dumps(result))


def configured_terms(mode, price, **kwargs):
    bundle = terms(mode, price, **kwargs)
    bundle["services"][0]["duration"] = DURATION
    return bundle


async def sent_quote(h, session, request, *, price, minutes, decision=None):
    view = await owner_get(session.owner, request.url + "/quote")
    quote = view["quote"]
    record(
        "quote",
        status=view["status"],
        reason=view.get("reason"),
        quote=quote and quote["quote_id"],
        phase=request.effect["phase"],
        deliveries=len(session.wire.sent),
    )
    assert quote and view["status"] == "SENT", (
        "The published terms did not produce a delivered quote"
    )
    material = quote["material"]
    if decision is None:
        assert quote["quote_id"] == str(request.effect["quote_id"])
        assert material["price_reference_id"] == material["price_calculation_id"]
    else:
        assert material["decision_id"] == material["price_reference_id"] == decision
    assert (material["amount_minor"], material["occupied_minutes"]) == (price, minutes)
    assert material["deposit"] == session.bundle["services"][0]["deposit"]
    assert (
        material["release_id"] == material["deposit_terms_version"] == session.published["release"]
    )
    assert material["duration_reference_id"] == material["assessment_id"]
    sent = await delivery(h, quote)
    [external] = session.wire.sent
    assert (sent["status"], sent["job_status"]) == ("SENT", "SUCCEEDED")
    assert sent["text"] == external["text"] == quote["text"]
    record(
        "price_and_duration",
        quote=quote["quote_id"],
        price=material["amount_minor"],
        minutes=material["occupied_minutes"],
        terms=material["deposit"],
        release=material["release_id"],
        calculation=material["price_reference_id"],
        assessment=material["duration_reference_id"],
        outbox=sent["outbox_id"],
    )
    assert all(
        request.totals[key] == 0
        for key in (
            "quote_acceptances",
            "service_orders",
            "service_sessions",
            "reservation_holds",
            "payment_obligations",
            "payment_movements",
            "appointments",
            "fiscal_receipt_obligations",
        )
    )
    return quote


async def pay_and_show(h, auth, session, booked, *, amount_minor):
    paid = await paid_visit(h, auth, session, booked, amount_minor=amount_minor)
    async with verify_reminder(
        h,
        session,
        booked,
        paid.visit,
        paid.jobs,
        replay_payment=paid.replay_payment,
    ) as done:
        before_ui = await counts(h)
        await show_booking(auth, session, booked, paid.visit, done, paid)
        assert await counts(h) == before_ui
    assert len(session.wire.sent) == 5 and session.wire.vision_calls == 1


async def test_a2_formula_and_percentage(scheduling_pg, auth, monkeypatch):
    h = scheduling_pg
    bundle = configured_terms("PERCENT_DEPOSIT", formula_price(), percent=25)
    record("case", id="A2")
    async with journey(h, auth, monkeypatch, bundle, paid=True) as session:
        request = await photo_request(h, session)
        quote = await sent_quote(h, session, request, price=350_000, minutes=90)
        material = quote["material"]
        [basis] = await query(
            h,
            """SELECT p.request_revision,p.release_id,p.policy,p.size_fact,p.size_mm,p.steps,
                      p.amount_minor,p.reason,s.release_id AS duration_release,s.duration_policy,
                      s.occupied_minutes,s.reason AS duration_reason
               FROM app.price_calculations p JOIN app.service_assessments s
                 ON (s.workspace_id,s.request_id,s.request_revision)=(p.workspace_id,p.request_id,p.request_revision)
               WHERE (p.workspace_id,p.id,s.id)=(:w,:p,:s)""",
            w=A,
            p=material["price_reference_id"],
            s=material["duration_reference_id"],
        )
        assert str(basis["release_id"]) == str(basis["duration_release"]) == material["release_id"]
        assert str(basis["request_revision"]) == request.detail["revision"]
        assert basis["policy"] == formula_price() and basis["duration_policy"] == DURATION
        assert (basis["size_mm"], basis["steps"], basis["amount_minor"], basis["reason"]) == (
            20,
            2,
            350_000,
            "SIZE_FORMULA",
        )
        assert (basis["occupied_minutes"], basis["duration_reason"]) == (90, "SIZE_DURATION_RULE")
        [size] = [fact for fact in request.detail["facts"] if fact["field"] == "approximate_size"]
        assert basis["size_fact"] == size
        booked = await choose_time(h, session, request, quote, 90)
        await pay_and_show(h, auth, session, booked, amount_minor=87_500)


async def test_a3_no_deposit(scheduling_pg, auth, monkeypatch):
    h = scheduling_pg
    record("case", id="A3")
    bundle = configured_terms("NONE", formula_price())
    async with journey(h, auth, monkeypatch, bundle, paid=False) as session:
        request = await photo_request(h, session)
        quote = await sent_quote(h, session, request, price=350_000, minutes=90)
        booked = await choose_time(h, session, request, quote, 90)
        visit = await no_deposit_visit(h, session, booked)
        async with verify_reminder(h, session, booked, visit, booked.jobs) as done:
            before_ui = await counts(h)
            await show_booking(auth, session, booked, visit, done, None)
            assert await counts(h) == before_ui
        assert (
            not session.shop.objects
            and not session.shop.requests
            and not session.shop.verified_gets
        )
        assert len(session.wire.sent) == 4 and session.wire.vision_calls == 1


async def test_a4_full_prepayment(scheduling_pg, auth, monkeypatch):
    h = scheduling_pg
    record("case", id="A4")
    bundle = configured_terms("FULL_PREPAYMENT", fixed_price(120_001))
    async with journey(h, auth, monkeypatch, bundle, paid=True) as session:
        request = await photo_request(h, session)
        quote = await sent_quote(h, session, request, price=120_001, minutes=90)
        booked = await choose_time(h, session, request, quote, 90)
        await pay_and_show(h, auth, session, booked, amount_minor=120_001)


async def test_a5_range_requires_exact_price(scheduling_pg, auth, monkeypatch):
    h = scheduling_pg
    record("case", id="A5")
    bundle = configured_terms("PERCENT_DEPOSIT", formula_price(range_add_minor=80_000), percent=25)
    async with journey(h, auth, monkeypatch, bundle, paid=True) as session:
        request = await photo_request(h, session)
        [calculation] = await query(
            h,
            """SELECT id,release_id,request_revision,amount_minor,lower_minor,upper_minor,outcome,authority
               FROM app.price_calculations WHERE (workspace_id,request_id)=(:w,:r)""",
            w=A,
            r=request.detail["request_id"],
        )
        assert str(calculation["release_id"]) == session.published["release"]
        assert str(calculation["request_revision"]) == request.detail["revision"]
        assert tuple(
            calculation[key]
            for key in ("outcome", "authority", "amount_minor", "lower_minor", "upper_minor")
        ) == (
            "RANGE",
            "PROVISIONAL",
            None,
            350_000,
            430_000,
        )
        view = await owner_get(session.owner, request.url + "/quote")
        approval = request.effect["approval_id"]
        record(
            "range",
            calculation=dict(calculation),
            quote_status=view["status"],
            reason=view["reason"],
            approval=approval,
            sends=len(session.wire.sent),
            counts=await counts(h),
        )
        assert view["quote"] is None and not view.get("agreement")
        assert approval or (view["status"], view["reason"]) == (
            "NEEDS_CLARIFICATION",
            "EXACT_PRICE_REQUIRED",
        )
        approval_url = request.url + "/approvals"
        if approval:
            card = await owner_get(session.owner, f"{approval_url}/{approval}")
            assert card["status"] == "PENDING" and card["decision"] is None
            basis = card["basis"]
            assert (
                basis["price_calculation_id"],
                basis["amount_minor"],
                basis["price_range"],
                basis["occupied_minutes"],
            ) == (
                str(calculation["id"]),
                None,
                None,
                90,
            )
        await owner_browser(
            session.app,
            auth,
            {
                "mode": "clarification",
                "workspace": A,
                "business": BA,
                "conversation": session.cid,
                "client": request.detail["client_id"],
                "request": request.detail["request_id"],
                "approval": approval,
                "approval_url": approval_url,
                "timezone": "Europe/Moscow",
            },
        )
        totals = await counts(h)
        assert all(
            totals[key] == 0
            for key in (
                "quotes",
                "quote_acceptances",
                "service_orders",
                "service_sessions",
                "reservation_holds",
                "payment_obligations",
                "payment_checkout_attempts",
                "payment_movements",
                "appointments",
                "fiscal_receipt_obligations",
            )
        )
        assert not session.wire.sent and not session.shop.objects and not session.shop.verified_gets
        assert [(method, path) for method, path, *_ in session.shop.requests] == [
            ("GET", "/v3/payments")
        ]


async def test_b1_price_decision(scheduling_pg, auth, monkeypatch):
    h = scheduling_pg
    record("case", id="B1")
    bundle = configured_terms("FIXED_DEPOSIT", MANUAL, amount=50_000)
    async with journey(h, auth, monkeypatch, bundle, paid=True) as session:
        request = await photo_request(h, session)
        [card] = (await owner_get(session.owner, f"/api/v1/workspaces/{A}/service-approvals"))[
            "items"
        ]
        assert card["approval_id"] == str(request.effect["approval_id"])
        assert card["request_id"] == request.detail["request_id"] and card["status"] == "PENDING"
        approval_url = f"{request.url}/approvals/{card['approval_id']}"
        card = await owner_get(session.owner, approval_url)
        basis = card["basis"]
        assert (basis["amount_minor"], basis["price_range"], basis["occupied_minutes"]) == (
            None,
            None,
            90,
        )
        assert basis["release_id"] == session.published["release"] and basis["assessment_id"]
        assert (await owner_get(session.owner, request.url + "/quote"))["quote"] is None
        record(
            "approval",
            approval=card["approval_id"],
            assessment=basis["assessment_id"],
            status=card["status"],
            duration=basis["occupied_minutes"],
            count=1,
        )
        await owner_browser(
            session.app,
            auth,
            {
                "mode": "approval",
                "workspace": A,
                "business": BA,
                "conversation": session.cid,
                "client": request.detail["client_id"],
                "request": request.detail["request_id"],
                "approval": card["approval_id"],
                "approval_url": approval_url,
                "timezone": "Europe/Moscow",
                "set_price_minor": 460_000,
            },
        )
        decided = await owner_get(session.owner, approval_url)
        assert decided["status"] == "APPROVED"
        decision = decided["decision"]
        assert (
            decision["submitted"]["amount_minor"] == 460_000
            and decision["submitted"]["occupied_minutes"] is None
        )
        assert decision["terms"]["occupied_minutes"] == 90
        assert decision["terms"]["duration_reference_id"] == basis["assessment_id"]
        record(
            "owner_decision",
            approval=decided["approval_id"],
            decision=decision["decision_id"],
            terms=decision["terms"],
        )
        jobs = await drain(h, request.worker)
        assert all(job["status"] == "SUCCEEDED" for job in jobs)
        quote = await sent_quote(
            h, session, request, price=460_000, minutes=90, decision=decision["decision_id"]
        )
        assert quote["material"]["duration_reference_id"] == basis["assessment_id"]
        booked = await choose_time(h, session, request, quote, 90)
        await pay_and_show(h, auth, session, booked, amount_minor=50_000)


async def pending_decision(session, request):
    [item] = (await owner_get(session.owner, f"/api/v1/workspaces/{A}/service-approvals"))["items"]
    assert str(request.effect["approval_id"]) == item["approval_id"]
    url = f"{request.url}/approvals/{item['approval_id']}"
    card = await owner_get(session.owner, url)
    assert card["status"] == "PENDING" and card["decision"] is None
    assert card["basis"]["intent_source"] == request.detail["intent_source"]
    return url, card


@pytest.mark.parametrize("change", ["edit", "client-withdrawal"])
async def test_b2_late_decision(scheduling_pg, auth, monkeypatch, change):
    h = scheduling_pg
    record("case", id="B2", change=change)
    bundle = configured_terms("FIXED_DEPOSIT", MANUAL, amount=50_000)
    if change == "client-withdrawal":
        monkeypatch.setattr(m11_a1, "A1Model", WithdrawalModel)
    async with journey(h, auth, monkeypatch, bundle, paid=False) as session:
        [policy] = await query(
            h,
            """INSERT INTO platform.owner_decision_wait_policies
                 (workspace_id,business_id,revision,enabled,delay_minutes) VALUES(:w,:b,1,true,5)
               RETURNING revision,delay_minutes""",
            w=A,
            b=BA,
        )
        request = await photo_request(h, session, owner_wait=True)
        url, card = await pending_decision(session, request)
        assert card["can_resolve"] and card["version"] == "1"
        old_form = {
            "expected_version": card["version"],
            "operation": "APPROVE",
            "action": "PREPARE_QUOTE",
            "amount_minor": 460_000,
        }
        scheduled = await wait(h, card)
        assert scheduled["due_at"] == datetime.fromisoformat(card["created_at"]) + timedelta(
            minutes=policy["delay_minutes"]
        )
        assert scheduled["policy_revision"] == policy["revision"]
        assert scheduled["status"] == "READY" and not card["wait_reminders"]
        assert not await session.delivery_worker().run_once()
        assert not session.wire.sent and not session.shop.requests

        async with reminder_clock(h, scheduled["due_at"] + timedelta(seconds=1)):
            assert await session.delivery_worker().run_once()
            after = await owner_get(session.owner, url)
            [mark] = after["wait_reminders"]
            assert (mark["source"], mark["ordinal"]) == ("APPROVAL", 1)
            finished = await wait(h, card)
            assert finished["job_id"] == scheduled["job_id"] and finished["status"] == "SUCCEEDED"
            await session.send(request.event)
            snapshot = await drain_owner_wait(h, session.delivery_worker())
            assert await owner_get(session.owner, url) == after
            assert len([job for job in snapshot if job["kind"] == "OWNER_DECISION_TIMER"]) == 1
            assert await wait(h, card) == finished and not session.wire.sent
            record(
                "owner_reminder",
                change=change,
                approval=card["approval_id"],
                job=scheduled["job_id"],
                due=scheduled["due_at"],
                reminders=[0, 1, 1],
                sends=0,
                policy=dict(policy),
            )
            await owner_browser(
                session.app,
                auth,
                {
                    "mode": "owner_wait",
                    "workspace": A,
                    "business": BA,
                    "conversation": session.cid,
                    "client": request.detail["client_id"],
                    "request": request.detail["request_id"],
                    "approval": card["approval_id"],
                    "approval_url": url,
                    "timezone": "Europe/Moscow",
                },
            )

            worker = request.worker
            if change == "edit":
                original = request.event["business_message"]
                edited = raw(
                    100003,
                    original["message_id"],
                    kind="EDIT",
                    photo=m11_a1.PHOTO,
                    value=m11_a1.TEXT.replace("20 mm", "30 mm"),
                )
                edited["edited_business_message"]["photo"] = original["photo"]
                request.model.values = FLOWER | {"approximate_size": "30 mm"}
                request.model.correction = True
                await session.send(edited)
            else:
                # Keep the fresh admission from C8. An exhausted budget must not mask a call.
                start = await session.start()
                worker, withdrawal_model = start()
                embeddings_before = len(session.embeddings.requests)
                withdrawal = reply(100003, 503, WITHDRAWAL)
                await session.send(withdrawal)
            jobs = await drain_owner_wait(h, worker)
            if change == "client-withdrawal":
                [withdrawn] = await query(
                    h,
                    """SELECT m.id,m.version,c.client_id,m.conversation_id FROM app.messages m
                       JOIN app.conversations c ON (c.workspace_id,c.id)=(m.workspace_id,m.conversation_id)
                       WHERE (m.workspace_id,m.conversation_id,m.direction,m.text)=(:w,:c,'INBOUND',:text)""",
                    w=A,
                    c=session.cid,
                    text=WITHDRAWAL,
                )
                # Preserve the 0058 diagnostic, then exercise the old owner command even
                # when the client action was handled before AI. Check zero calls below.
                if withdrawal_model.requests:
                    assert len(withdrawal_model.requests) == 1
                    assert withdrawal_model.answer.kind == "handoff"
                assert str(withdrawn["client_id"]) == request.detail["client_id"]
                record("withdrawal", **dict(withdrawn), model_calls=len(withdrawal_model.requests))
            dead = [dict(job) for job in jobs if job["status"] == "DEAD"]
            changed = await owner_get(session.owner, url)
            record(
                "changed_basis",
                change=change,
                status=changed["status"],
                valid=changed["authorization_current"],
                can_resolve=changed["can_resolve"],
                dead=dead,
            )
            response = await session.owner.client.post(url, headers=session.token, json=old_form)
            body = response.json()
            after = await counts(h)
            quote_view = await owner_get(session.owner, request.url + "/quote")
            record(
                "old_decision",
                change=change,
                status=response.status_code,
                result=body.get("status"),
                error=body.get("error", {}).get("code"),
                approval=card["approval_id"],
                decision=(body.get("decision") or {}).get("decision_id"),
                quote_status=quote_view["status"],
                quote_id=(quote_view["quote"] or {}).get("quote_id"),
                counts=after,
                sends=len(session.wire.sent),
                shop_calls=len(session.shop.requests),
            )
            assert response.status_code == 409 and body["error"]["code"] in {
                "STALE_STATE",
                "APPROVAL_REVOKED",
            }, (
                "B2: the old decision must be refused after the client changes or withdraws the request"
            )
            assert (
                changed["status"] in {"STALE", "REVOKED"} and not changed["authorization_current"]
            )
            assert not changed["can_resolve"] and changed["decision"] is None
            assert not dead and not session.wire.sent and not session.shop.requests
            assert all(
                after[key] == 0
                for key in (
                    "quotes",
                    "quote_acceptances",
                    "service_orders",
                    "service_sessions",
                    "reservation_holds",
                    "payment_obligations",
                    "payment_checkout_attempts",
                    "payment_movements",
                    "appointments",
                    "fiscal_receipt_obligations",
                )
            )
            if change == "client-withdrawal":
                assert not withdrawal_model.requests
                assert len(session.embeddings.requests) == embeddings_before
                assert quote_view["quote"] is None
                await session.send(withdrawal)
                replay_worker, replay_model = start()
                replay_jobs = await drain_owner_wait(h, replay_worker)
                assert not any(job["status"] == "DEAD" for job in replay_jobs)
                assert (
                    not replay_model.requests
                    and len(session.embeddings.requests) == embeddings_before
                )
                persisted = await owner_get(session.owner, url)
                assert persisted["approval_id"] == card["approval_id"]
                assert persisted["status"] == changed["status"] and not persisted["can_resolve"]
                assert persisted["decision"] is None
                retry = await session.owner.client.post(url, headers=session.token, json=old_form)
                assert (
                    retry.status_code == 409
                    and retry.json()["error"]["code"] == body["error"]["code"]
                )
                assert await counts(h) == after
                assert not session.wire.sent and not session.shop.requests
