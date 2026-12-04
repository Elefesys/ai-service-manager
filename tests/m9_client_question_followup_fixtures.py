"""Finite two-transport M9.2A fixtures for the TEST-owned PostgreSQL database."""

import json
from contextlib import asynccontextmanager
from datetime import UTC
from uuid import UUID

import httpx
from asm.messaging.adapter import ControlledAdapter
from asm.messaging.results import AISendPermit
from asm.scheduling.conversation import DATE_QUESTION
from m7_scheduling_fixtures import ZONE
from test_m3_1_native_context_postgres import claim_job, scalar
from test_m3_1_turns_postgres import wait_due
from test_m4_delivery_postgres import application, run_turn
from test_m6_quote_acceptance_postgres import process, telegram_inbox, tg_reply
from test_m7_scheduling_intents_postgres import SchedulingChat, SchedulingWire, query, sample
from test_m9_appointment_reminder_postgres import PREFIX, TelegramWire, execute
from test_tenancy_postgres import BA, UA, A

QUESTION = "Когда можно на розу завтра или послезавтра после обеда?"
PROMPT = DATE_QUESTION
FOLLOWUP = "Подскажите, на какую дату посмотреть варианты?"


class FollowupWire(SchedulingWire):
    async def send(self, permit):
        if isinstance(permit, AISendPermit):
            return await super().send(permit)
        assert permit.provider == "CONTROLLED" and permit.text == FOLLOWUP
        self.texts.append(permit.text)
        return await ControlledAdapter.send(self, permit)


class QuestionTelegramWire(TelegramWire):
    refuse_reminders = False
    accepted_reminders = 0

    @property
    def followups(self):
        return [body for body in self.sent if body["text"] == FOLLOWUP]

    async def request(self, request):
        body = json.loads(request.content)
        value = body.get("text", "")
        reminder = value == FOLLOWUP or value.startswith(PREFIX)
        if self.refuse_reminders and reminder:
            self.sent.append(body)
            return httpx.Response(
                403, json={"ok": False, "error_code": 403, "description": "Forbidden"}
            )
        if self.lost_ack and body.get("text") == FOLLOWUP:
            self.sent.append(body)
            raise httpx.ReadTimeout(
                "Lost response after accepting the test follow-up", request=request
            )
        response = await super().request(request)
        if reminder and response.status_code == 200 and response.json()["ok"] is True:
            self.accepted_reminders += 1
        return response


async def enable(h, *, quiet=(0, 0), interval=0, useful=30, zone=ZONE, enabled=True):
    await execute(
        h,
        """INSERT INTO platform.client_question_followup_policies(
          workspace_id,business_id,revision,enabled,delay_minutes,useful_minutes,
          policy_timezone,quiet_start_minute,quiet_end_minute,min_interval_minutes,owner_user_account_id)
        VALUES(:ws,:business,1,:enabled,10,:useful,:zone,:start,:end,:interval,:owner)""",
        ws=A,
        business=BA,
        enabled=enabled,
        useful=useful,
        zone=zone,
        start=quiet[0],
        end=quiet[1],
        interval=interval,
        owner=UA,
    )


async def question_chat(h, auth):
    token, rose, swallow, scope = await sample(h, auth)
    chat = SchedulingChat(h, UUID(rose.selection.conversation_id), scope)
    chat.wire = FollowupWire()
    return token, rose, swallow, chat


async def goal(h, question_outbox):
    rows = await query(
        h,
        """SELECT f.*,j.status AS job_status,j.available_at,j.outbox_id,
          b.status AS delivery,b.attempt_id,m.text
        FROM platform.client_question_followups f
        JOIN platform.messaging_jobs j ON (j.workspace_id,j.id)=(f.workspace_id,f.id)
        LEFT JOIN app.outbox_events b ON (b.workspace_id,b.id)=(j.workspace_id,j.outbox_id)
        LEFT JOIN app.messages m ON (m.workspace_id,m.id)=(f.workspace_id,f.message_id)
        WHERE f.question_outbox_id=:outbox""",
        outbox=question_outbox,
    )
    assert len(rows) <= 1
    return rows[0] if rows else None


@asynccontextmanager
async def reach(h, target, *, now=None, wake=True):
    signature = "platform.client_question_followup_now()"
    original = await scalar(
        h, "SELECT pg_get_functiondef(to_regprocedure(:signature))", signature=signature
    )
    instant = (now or target["due_at"]).astimezone(UTC).isoformat()
    assert original.count("clock_timestamp()") == 1
    await execute(h, original.replace("clock_timestamp()", f"'{instant}'::timestamptz"))
    if wake:
        assert (
            await execute(
                h,
                """UPDATE platform.messaging_jobs SET available_at=clock_timestamp()
                   WHERE id=:id AND status='READY'""",
                id=target["id"],
            )
            == 1
        )
    try:
        yield
    finally:
        await execute(h, original)


async def prepare_telegram_question(h, work, transport):
    """Pin only the DATE action in a real synthetic Telegram AI reply."""
    incoming = tg_reply(h, QUESTION)
    received = await telegram_inbox(h, incoming)
    processed = await process(h, received)
    turn = await scalar(
        h,
        """SELECT turn_id FROM app.conversation_turn_messages
          WHERE workspace_id=:ws AND message_id=:message""",
        ws=A,
        message=processed.message_id,
    )
    await wait_due(h, turn)
    group_job = await scalar(
        h,
        """SELECT j.id FROM platform.messaging_jobs j JOIN app.conversation_turns t
          ON (t.workspace_id,t.id,t.revision)=(j.workspace_id,j.turn_id,j.turn_revision)
          WHERE t.id=:turn AND j.step='GROUP' AND j.status='READY'""",
        turn=turn,
    )
    grouped = await h.kernel.process_turn(await claim_job(h, group_job))
    source = await scalar(
        h,
        """SELECT id FROM platform.messaging_jobs WHERE workspace_id=:ws
          AND turn_id=:turn AND turn_revision=:rev AND step='TEST_CONSUME'""",
        ws=A,
        turn=turn,
        rev=grouped.turn_revision,
    )
    from asm.ai.contracts import AdapterResponse

    answer = AdapterResponse(
        kind="OUTPUT",
        output_json=json.dumps(
            {"kind": "reply", "text": PROMPT, "reason": None}, ensure_ascii=False
        ),
    )
    worker, model = application(h, (answer,), telegram=transport)
    _, delivery = await run_turn(h, worker, await claim_job(h, source))
    assert len(model.requests) == 1 and delivery["selected_kind"] == "reply"
    assert (
        await execute(
            h,
            """INSERT INTO platform.scheduling_turn_actions(workspace_id,business_id,conversation_id,client_id,
          run_id,source_message_id,source_version,transaction_id,intent,phase,selection,timezone,result,outbox_id)
        SELECT r.workspace_id,r.business_id,r.conversation_id,r.client_id,r.id,m.id,
          platform.quote_hash(jsonb_build_array(m.version,platform.message_effective(m.workspace_id,m.id))),
          pg_current_xact_id(),'list_availability','DONE',CAST(:selection AS jsonb),:zone,CAST(:result AS jsonb),:box
        FROM platform.ai_runs r JOIN app.messages m
          ON (m.workspace_id,m.conversation_id,m.connection_id)=(r.workspace_id,r.conversation_id,r.connection_id)
        WHERE r.id=:run AND m.id=:message""",
            run=delivery["run_id"],
            message=processed.message_id,
            box=delivery["outbox_id"],
            zone=ZONE,
            selection=work.selection.model_dump_json(),
            result=json.dumps(
                {
                    "outcome": "CLARIFICATION",
                    "preference": {
                        "question": "DATE",
                        "request_id": work.selection.request_id,
                        "day": None,
                        "period": "AFTERNOON",
                        "not_before_minute": None,
                    },
                }
            ),
        )
        == 1
    )
    return worker, delivery, incoming
