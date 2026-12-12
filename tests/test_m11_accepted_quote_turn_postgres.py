"""M6 completion and ordinary scheduling share the canonical Telegram Turn."""

from contextlib import aclosing
from uuid import uuid4

import pytest
from asm.messaging.database import MessagingDatabase
from asm.messaging.errors import Code, MessagingError
from generic_pg_schema import assert_current_schema, assert_schema
from m7_scheduling_fixtures import Work
from m7_scheduling_fixtures import scheduling_pg as scheduling_pg
from m11_a1 import LIST_REQUEST, Wire
from sqlalchemy.exc import SQLAlchemyError
from test_m2_1_schema_postgres import _migrate
from test_m3_1_native_context_postgres import claim_job, control, reconcile, scalar
from test_m3_1_turns_postgres import seal
from test_m4_delivery_postgres import run_turn
from test_m4_reply_rights_postgres import telegram
from test_m6_quote_acceptance_postgres import (
    edit_reply,
    exact_ready,
    new_reply,
    process,
    read,
    telegram_inbox,
    telegram_send,
    tg_reply,
)
from test_m6_quote_delivery_postgres import approval_pg as approval_pg
from test_m6_quote_delivery_postgres import assessment_pg as assessment_pg
from test_m6_quote_delivery_postgres import auth as auth
from test_m6_quote_delivery_postgres import db as db
from test_m6_quote_delivery_postgres import intake_pg as intake_pg
from test_m6_quote_delivery_postgres import portfolio_runtime_pg as portfolio_runtime_pg
from test_m6_quote_delivery_postgres import pricing_pg as pricing_pg
from test_m6_quote_delivery_postgres import search_pg as search_pg
from test_m6_quote_delivery_postgres import seeded as seeded
from test_m6_quote_delivery_postgres import service_request_pg as service_request_pg
from test_m7_scheduling_intents_postgres import SchedulingChat, configure_wide, scope_for

pytestmark = pytest.mark.integration


async def turn_id(h, message_id):
    return await scalar(
        h, "SELECT turn_id FROM app.conversation_turn_messages WHERE message_id=:m", m=message_id
    )


async def consumer(h, turn):
    grouped = await seal(h, turn)
    job = await scalar(
        h,
        """SELECT id FROM platform.messaging_jobs WHERE turn_id=:turn
        AND turn_revision=:revision AND step='TEST_CONSUME'""",
        turn=turn,
        revision=grouped.turn_revision,
    )
    return await claim_job(h, job)


async def state(h, claim):
    return await scalar(
        h,
        """SELECT jsonb_build_array(j.status,j.turn_outcome,j.error_code,
          j.accepted_quote_claim_hash IS NOT NULL,
          (SELECT count(*) FROM platform.ai_deliveries d WHERE d.source_job_id=j.id))
        FROM platform.messaging_jobs j WHERE j.id=:id""",
        id=claim.job_id,
    )


async def test_populated_upgrade_preserves_acceptance_and_replays_the_winning_claim(
    scheduling_pg, auth
):
    h = scheduling_pg
    _, _, _, url, quote = await exact_ready(h, auth, use_telegram=True)
    await telegram_send(h, quote)
    phrase = f"Принимаю {quote['code']}"
    await _migrate("downgrade", "0057")
    try:
        async with h.migrator.connect() as connection:
            await assert_schema(connection, "0057", "telegram_service_request_schema_profile")
        inbound = await new_reply(h, phrase)
        assert inbound.quote_reply.outcome == "ACCEPTED"
        agreement = (await read(h, auth, url))["agreement"]
        source = await consumer(h, await turn_id(h, inbound.message_id))
    finally:
        await _migrate("upgrade", "0058")
    async with h.migrator.connect() as connection:
        await assert_current_schema(connection)
    assert (await read(h, auth, url))["agreement"] == agreement

    async def before_commit(point):
        if point == "ai_enqueue_before_commit":
            raise SQLAlchemyError("synthetic enqueue rollback")

    with pytest.raises(SQLAlchemyError, match="rollback"):
        await MessagingDatabase(h.runtime.engine, barrier=before_commit).enqueue_ai(source)
    assert await state(h, source) == ["RUNNING", None, None, False, 0]

    bad = source.model_copy(update={"claim_token": uuid4()})

    async def reject_other_claim():
        with pytest.raises(MessagingError) as rejected:
            await h.kernel.enqueue_ai(bad)
        assert rejected.value.code == Code.STALE_CLAIM

    async def after_commit(name):
        if name == "ai_enqueue_after_commit":
            raise SQLAlchemyError("synthetic lost enqueue ACK")

    await reject_other_claim()
    with pytest.raises(SQLAlchemyError, match="lost enqueue ACK"):
        await MessagingDatabase(h.runtime.engine, barrier=after_commit).enqueue_ai(source)
    assert await MessagingDatabase(h.runtime.engine).enqueue_ai(source) is None
    await reject_other_claim()

    assert await state(h, source) == ["SUCCEEDED", "OBSERVED", None, True, 0]
    assert (await read(h, auth, url))["agreement"] == agreement


async def test_mixed_turn_delivers_options_for_the_separate_question(scheduling_pg, auth):
    h = scheduling_pg
    cid, token, _, url, quote = await exact_ready(h, auth, use_telegram=True)
    await telegram_send(h, quote)
    acceptance = await telegram_inbox(h, tg_reply(h, f"Принимаю {quote['code']}"))
    question = await telegram_inbox(h, tg_reply(h, LIST_REQUEST))
    first = await process(h, acceptance)
    second = await process(h, question)
    tid = await turn_id(h, first.message_id)
    assert await turn_id(h, second.message_id) == tid
    agreement = (await read(h, auth, url))["agreement"]
    assert agreement["source"]["message_id"] == str(first.message_id)
    await configure_wide(h, auth, token, Work(url, agreement))

    wire = Wire()
    async with aclosing(telegram(wire.request)) as tg:
        chat = SchedulingChat(h, cid, await scope_for(h, cid), telegram=tg)
        await chat.start()
        source = await consumer(h, tid)
        generation, outgoing = await run_turn(h, chat.worker, source)
        assert await state(h, source) == ["SUCCEEDED", "OBSERVED", None, False, 1]
        await chat.worker.execute(await claim_job(h, outgoing["send_job_id"]))
    [sent] = wire.sent
    assert len(chat.model.requests) == 1 and "S-" in sent["text"]
    assert (
        await scalar(
            h,
            """SELECT a.source_message_id FROM platform.scheduling_turn_actions a
        JOIN platform.ai_deliveries d ON (d.workspace_id,d.run_id)=(a.workspace_id,a.run_id)
        JOIN app.outbox_events b ON (b.workspace_id,b.id)=(a.workspace_id,a.outbox_id)
        WHERE d.job_id=:job AND b.status='SENT'""",
            job=generation.job_id,
        )
        == second.message_id
    )


@pytest.mark.parametrize("kind", ["forwarded", "foreign", "edited", "takeover"])
async def test_only_current_own_accepted_messages_consume_the_turn(scheduling_pg, auth, kind):
    h = scheduling_pg
    cid, _, _, _, quote = await exact_ready(h, auth, use_telegram=True)
    await telegram_send(h, quote)
    phrase = f"Принимаю {quote['code']}"
    if kind == "foreign":
        chat = str(int(h.intake_scope["chat"]) + 9999)
        greeting = await new_reply(h, "Здравствуйте!", chat=chat)
        cid = await scalar(
            h, "SELECT conversation_id FROM app.messages WHERE id=:m", m=greeting.message_id
        )
        await reconcile(h, cid)
        await control(h, cid)
        inbound = await new_reply(h, phrase, chat=chat)
    else:
        extra = {"forward_origin": {"type": "hidden_user"}} if kind == "forwarded" else {}
        original = tg_reply(h, phrase, **extra)
        inbound = await process(h, await telegram_inbox(h, original))
        if kind == "edited":
            assert inbound.quote_reply.outcome == "ACCEPTED"
            edited = await telegram_inbox(h, edit_reply(h, original, phrase))
            await process(h, edited)
            assert await scalar(
                h,
                """SELECT max_edit_at IS NOT NULL FROM platform.message_material_targets
                WHERE message_id=:m""",
                m=inbound.message_id,
            )

    source = await consumer(h, await turn_id(h, inbound.message_id))
    if kind == "takeover":
        assert inbound.quote_reply.outcome == "ACCEPTED"
        await control(h, cid, "TAKEOVER")
        with pytest.raises(MessagingError) as rejected:
            await h.kernel.enqueue_ai(source)
        assert rejected.value.code in {Code.AI_STALE, Code.NOT_ALLOWED, Code.STALE_CLAIM}
        assert (await state(h, source))[3:] == [False, 0]
    elif kind == "edited":
        assert not await scalar(
            h,
            "SELECT platform.accepted_quote_turn(j) FROM platform.messaging_jobs j WHERE id=:id",
            id=source.job_id,
        )
        assert (await state(h, source))[3:] == [False, 0]
    else:
        assert inbound.quote_reply is None
        assert await h.kernel.enqueue_ai(source) is not None
        assert (await state(h, source))[3:] == [False, 1]
