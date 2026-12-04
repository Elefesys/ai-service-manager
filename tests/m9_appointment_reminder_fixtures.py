"""Synthetic accepted work on another Telegram chat, before any calendar command."""

import json
from uuid import UUID, uuid4

from m7_scheduling_fixtures import Work, booking_contract
from sqlalchemy import text
from test_m2_3_db_postgres import BOT, EXTERNAL, OWNER, observed
from test_m3_1_native_context_postgres import scalar
from test_m4_runtime_postgres import owner
from test_m5_knowledge_postgres import publish_configuration
from test_m6_quote_acceptance_postgres import process, telegram_inbox, tg_reply
from test_m6_service_requests_api_postgres import route
from test_tenancy_postgres import BA, A

OTHER_CONNECTION = "m9-second-test-business"


async def accepted_work_for_reminder(h, template, chat, *, business=BA):
    """Reuse agreed service terms while giving each test booking its own order and session."""
    external = EXTERNAL
    if business != BA:
        external = OTHER_CONNECTION
        await publish_configuration(h, booking_contract("NONE"), business=business)
        await scalar(
            h,
            """SELECT platform.initialize_telegram_connection(
              :ws,:b,:bot,:external,:owner,CAST(:observation AS jsonb))""",
            ws=A,
            b=business,
            bot=BOT,
            external=external,
            owner=OWNER,
            observation=json.dumps(observed(external_connection_id=external)),
        )

    receipt = await telegram_inbox(
        h,
        tg_reply(
            h,
            "Подтверждаю ещё один согласованный сеанс",
            chat=chat,
            business_connection_id=external,
        ),
    )
    accepted = await process(h, receipt)
    async with h.migrator.begin() as conn:
        conversation, connection, client = (
            await conn.execute(
                text("""SELECT c.id,c.connection_id,c.client_id FROM app.conversations c JOIN app.messages m
                ON (m.workspace_id,m.conversation_id)=(c.workspace_id,c.id) WHERE m.id=:message"""),
                {"message": accepted.message_id},
            )
        ).one()
        assert client == UUID(template.selection.client_id)
        release = (
            await conn.execute(
                text("""SELECT active_release_id FROM platform.business_configuration_state
                WHERE (workspace_id,business_id)=(:ws,:b)"""),
                {"ws": A, "b": business},
            )
        ).scalar_one()
        request, quote, acceptance, order, session = (uuid4() for _ in range(5))
        material = template.material | {
            "business_id": str(business),
            "conversation_id": str(conversation),
            "request_id": str(request),
            "release_id": str(release),
            "deposit_terms_version": str(release),
        }
        args = {
            "request": request,
            "quote": quote,
            "acceptance": acceptance,
            "order": order,
            "session": session,
            "business": business,
            "conversation": conversation,
            "connection": connection,
            "client": client,
            "message": accepted.message_id,
            "inbox": receipt.inbox_id,
            "release": release,
            "source_request": template.selection.request_id,
            "source_quote": template.selection.quote_id,
            "material": json.dumps(material),
        }
        await conn.execute(
            text("""INSERT INTO app.service_requests (
          workspace_id,id,business_id,conversation_id,client_id,intent_message_id,intent_source_version,
          release_id,service_id,service_name,template_revision,revision,facts,missing,conflicts,question)
          SELECT workspace_id,:request,:business,:conversation,:client,:message,intent_source_version,
            :release,service_id,service_name,template_revision,revision,facts,missing,conflicts,question
          FROM app.service_requests WHERE id=CAST(:source_request AS uuid)"""),
            args,
        )
        await conn.execute(
            text("""INSERT INTO app.quotes (
          workspace_id,id,business_id,conversation_id,client_id,request_id,request_revision,version,code,
          material,basis_sha256,terms_sha256,text,release_id,prepared_by,membership_version,account_version,
          created_at,expires_at)
          SELECT workspace_id,:quote,:business,:conversation,:client,:request,request_revision,version,
            platform.quote_code(CAST(:quote AS uuid)),CAST(:material AS jsonb),
            platform.quote_hash(CAST(:material AS jsonb)),
            platform.quote_hash(jsonb_build_array('quote_v1',CAST(:quote AS uuid),version,
              platform.quote_code(CAST(:quote AS uuid)),platform.quote_timestamp(expires_at),CAST(:material AS jsonb),text)),
            text,:release,prepared_by,membership_version,account_version,created_at,expires_at
          FROM app.quotes WHERE id=CAST(:source_quote AS uuid)"""),
            args,
        )
        await conn.execute(
            text("""INSERT INTO platform.quote_delivery_intents(workspace_id,quote_id,connection_id,control_generation)
              SELECT workspace_id,:quote,connection_id,control_generation
              FROM app.conversations WHERE id=:conversation"""),
            args,
        )
        await conn.execute(
            text("""INSERT INTO app.quote_acceptances (
          workspace_id,id,request_id,quote_id,conversation_id,connection_id,message_id,inbox_id,source_version,accepted_at)
          SELECT workspace_id,:acceptance,:request,:quote,:conversation,:connection,id,:inbox,
            platform.quote_hash(jsonb_build_array(version,platform.message_effective(workspace_id,id))),clock_timestamp()
          FROM app.messages WHERE id=:message"""),
            args,
        )
        await conn.execute(
            text(
                "INSERT INTO app.service_orders(workspace_id,id,request_id,acceptance_id) VALUES(:ws,:order,:request,:acceptance)"
            ),
            args | {"ws": A},
        )
        await conn.execute(
            text(
                "INSERT INTO app.service_sessions(workspace_id,id,order_id) VALUES(:ws,:session,:order)"
            ),
            args | {"ws": A},
        )
    if business != BA:
        await owner(h, conversation)
        assert (
            await scalar(
                h, "SELECT control_mode FROM app.conversations WHERE id=:id", id=conversation
            )
            == "AI"
        )

    return Work(
        f"{route(conversation, business=business)}/{request}",
        {
            "quote": {"quote_id": str(quote), "material": material},
            "order_id": str(order),
            "session_id": str(session),
        },
    )
