"""Synthetic U5 facts on the isolated PostgreSQL test database."""

import json
from contextlib import asynccontextmanager
from dataclasses import dataclass
from uuid import UUID, uuid4

import pytest_asyncio
from m5_configuration_fixtures import configuration_bundle
from m10_platform_ops_fixtures import Pilot, effects, prepared_pilot
from sqlalchemy import text

PRIVATE_TEXT = "U5-PRIVATE-MESSAGE"
PRIVATE_FIELD = "U5-PRIVATE-CLIENT-FIELD"
PRIVATE_FILE = "U5-PRIVATE-FILE"
PRIVATE_SHOP = "884407771235"
MARKERS = (PRIVATE_TEXT, PRIVATE_FIELD, PRIVATE_FILE, PRIVATE_SHOP)
BUSINESS_NAME = "U5 · тестовый бизнес"
REASON = "Проверить редакцию заявки"
API = "/api/v1"
OPS = f"{API}/ops"


@dataclass(frozen=True)
class Subject:
    workspace: UUID
    business: UUID
    request: UUID
    conversation: UUID

    @property
    def path(self):
        return (
            f"/workspaces/{self.workspace}/businesses/{self.business}"
            f"/service-requests/{self.request}/support-access"
        )

    @property
    def owner_url(self):
        return API + self.path

    def ops_url(self, grant):
        return f"{OPS}{self.path}/{grant}"


@dataclass(frozen=True)
class SupportPilot:
    platform: Pilot
    operator: UUID
    other_operator: UUID
    a: Subject
    b: Subject
    foreign: Subject
    migrator: object
    runtime: object


async def seed_business(connection, workspace, business, owner):
    release, channel = uuid4(), uuid4()
    ids = {
        "workspace": workspace,
        "business": business,
        "owner": owner,
        "release": release,
        "channel": channel,
    }
    await connection.execute(
        text("""
          INSERT INTO platform.business_configuration_releases(
            workspace_id,business_id,id,source_draft_version,body,published_by,published_at)
          VALUES(:workspace,:business,:release,1,CAST(:bundle AS jsonb),:owner,clock_timestamp())
        """),
        ids | {"bundle": json.dumps(configuration_bundle())},
    )
    await connection.execute(
        text("""
          INSERT INTO app.channel_connections(
            workspace_id,id,business_id,provider,bot_identity,external_connection_id)
          VALUES(:workspace,:channel,:business,'CONTROLLED','u5-fixture',CAST(:channel AS text))
        """),
        ids,
    )
    return release, channel


async def seed_subject(connection, workspace, business, release, channel, revision):
    request, conversation, client, identity, message, image = (uuid4() for _ in range(6))
    ctx = dict(
        workspace=workspace,
        business=business,
        release=release,
        channel=channel,
        request=request,
        conversation=conversation,
        client=client,
        identity=identity,
        message=message,
        image=image,
        peer=str(client),
        revision=revision,
    )

    async def insert(sql, **data):
        await connection.execute(text(sql), ctx | data)

    await insert("INSERT INTO app.clients(workspace_id,id) VALUES(:workspace,:client)")
    await insert("""
      INSERT INTO app.client_identities(workspace_id,id,client_id,provider,external_user_id)
      VALUES(:workspace,:identity,:client,'CONTROLLED',:peer)
    """)
    await insert("""
      INSERT INTO app.conversations(workspace_id,id,connection_id,business_id,client_id,identity_id,provider_chat_id)
      VALUES(:workspace,:conversation,:channel,:business,:client,:identity,:peer)
    """)
    await insert(
        """
      INSERT INTO app.messages(workspace_id,id,conversation_id,connection_id,provider_chat_id,
        provider_message_id,direction,content_type,text,projection_fingerprint,occurred_at)
      VALUES(:workspace,:message,:conversation,:channel,:peer,'1','INBOUND','TEXT',
        :body,sha256(convert_to(:body,'UTF8')),clock_timestamp())
    """,
        body=PRIVATE_TEXT,
    )
    await insert(
        """
      INSERT INTO app.messages(workspace_id,id,conversation_id,connection_id,provider_chat_id,
        provider_message_id,direction,content_type,image_file_id,projection_fingerprint,occurred_at)
      VALUES(:workspace,:image,:conversation,:channel,:peer,'2','INBOUND','IMAGE_REFERENCE',
        :file,sha256(convert_to(:file,'UTF8')),clock_timestamp())
    """,
        file=PRIVATE_FILE,
    )
    await insert("""
      INSERT INTO app.file_objects(workspace_id,message_id,connection_id,conversation_id)
      VALUES(:workspace,:image,:channel,:conversation)
    """)
    source = {
        "message_id": str(message),
        "source_version": "a" * 64,
        "quote": "",
        "analysis_id": None,
        "analysis_sha256": None,
    }
    facts = [
        {
            "field": "idea",
            "value": PRIVATE_FIELD,
            "status": "client-stated",
            "source": source,
            "confirmed_by": None,
            "conflict": False,
        }
    ]
    await insert(
        """
      INSERT INTO app.service_requests(workspace_id,id,business_id,conversation_id,client_id,intent_message_id,
        intent_source_version,release_id,service_id,service_name,template_revision,revision,facts,missing,conflicts)
      VALUES(:workspace,:request,:business,:conversation,:client,:message,:fingerprint,:release,
        'tattoo','Тестовая услуга','tattoo_intake_v1',:revision,CAST(:facts AS jsonb),'[]','[]')
    """,
        fingerprint=source["source_version"],
        facts=json.dumps(facts, ensure_ascii=False),
    )
    return Subject(workspace, business, request, conversation)


@asynccontextmanager
async def prepared_support(db):
    pilot = Pilot(label="u5-pilot", neighbor_label="u5-neighbor")
    async with prepared_pilot(db, pilot) as (_, (operator, other), runtime, migrator, *_):
        foreign_owner, foreign_business = uuid4(), uuid4()
        ids = {
            "a": pilot.workspace,
            "b": pilot.neighbor,
            "business": pilot.business,
            "owner": pilot.owner,
            "foreign_owner": foreign_owner,
            "foreign_business": foreign_business,
        }
        async with migrator.begin() as connection:
            await connection.execute(
                text("UPDATE app.businesses SET name=:name WHERE workspace_id=:a AND id=:business"),
                ids | {"name": BUSINESS_NAME},
            )
            await connection.execute(
                text("INSERT INTO platform.user_accounts(id) VALUES(:foreign_owner)"), ids
            )
            await connection.execute(
                text("""
                  INSERT INTO platform.workspace_memberships(workspace_id,user_account_id,role)
                  VALUES(:b,:foreign_owner,'OWNER')
                """),
                ids,
            )
            await connection.execute(
                text(
                    "INSERT INTO app.businesses(workspace_id,id,name) VALUES(:b,:foreign_business,'U5 сосед')"
                ),
                ids,
            )
            release, channel = await seed_business(
                connection, pilot.workspace, pilot.business, pilot.owner
            )
            a = await seed_subject(connection, pilot.workspace, pilot.business, release, channel, 2)
            b = await seed_subject(connection, pilot.workspace, pilot.business, release, channel, 1)
            release, channel = await seed_business(
                connection, pilot.neighbor, foreign_business, foreign_owner
            )
            foreign = await seed_subject(
                connection, pilot.neighbor, foreign_business, release, channel, 1
            )
            await connection.execute(
                text("""
                  INSERT INTO platform.payment_checkout_test_shops(workspace_id,business_id,shop_id,return_url)
                  VALUES(:a,:business,:shop,'https://u5-private.invalid/payment-return')
                """),
                ids | {"shop": PRIVATE_SHOP},
            )
        try:
            yield SupportPilot(pilot, operator, other, a, b, foreign, migrator, runtime)
        finally:
            async with migrator.begin() as connection:
                for table in (
                    "platform.support_access_audit",
                    "platform.support_access_grants",
                    "app.service_requests",
                    "app.file_objects",
                    "platform.payment_checkout_test_shops",
                    "platform.business_configuration_releases",
                ):
                    await connection.execute(
                        text(f"DELETE FROM {table} WHERE workspace_id IN (:a,:b)"), ids
                    )
                await connection.execute(
                    text("""
                      DELETE FROM platform.workspace_memberships WHERE user_account_id=:foreign_owner
                    """),
                    ids,
                )
                await connection.execute(
                    text("DELETE FROM platform.user_accounts WHERE id=:foreign_owner"), ids
                )


@pytest_asyncio.fixture
async def support(db):
    async with prepared_support(db) as pilot:
        yield pilot


async def snapshot(pilot):
    async with pilot.migrator.connect() as connection:
        values = (
            await connection.execute(
                text("SELECT id,revision FROM app.service_requests WHERE id IN (:a,:b,:foreign)"),
                {"a": pilot.a.request, "b": pilot.b.request, "foreign": pilot.foreign.request},
            )
        ).all()
        operations = (
            (
                await connection.execute(
                    text("""
                  SELECT
                    (SELECT count(*) FROM app.payment_movements WHERE workspace_id IN (:a,:b)) AS payment_movements,
                    (SELECT count(*) FROM platform.payment_refund_intents WHERE workspace_id IN (:a,:b)) AS refunds
                """),
                    {"a": pilot.a.workspace, "b": pilot.foreign.workspace},
                )
            )
            .mappings()
            .one()
        )
    return (
        await effects(pilot.migrator, pilot.platform)
        | dict(operations)
        | {"revisions": dict(values)}
    )


async def audit(pilot):
    async with pilot.migrator.connect() as connection:
        rows = (
            await connection.execute(
                text("""
                  SELECT * FROM platform.support_access_audit
                  WHERE actor_id=ANY(:actors) ORDER BY occurred_at,correlation_id
                """),
                {"actors": [pilot.platform.owner, pilot.operator, pilot.other_operator]},
            )
        ).mappings()
        return [dict(row) for row in rows]
