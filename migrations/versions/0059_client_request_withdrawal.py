"""Record authenticated client withdrawal of a service request."""

import hashlib
import re

from alembic import op

revision = "0059"
down_revision = "0058"
branch_labels = None
depends_on = None

PROFILE = "platform.client_request_withdrawal_schema_profile()"
FORM = "platform.client_withdrawal_form(text)"
LATEST = "platform.client_request_last_withdrawal(app.service_requests)"
REPRICE_SIZE = "platform.client_reprice_size_mm(text)"
REPRICE_SOURCE = "platform.client_reprice_source(app.service_requests,jsonb,boolean)"
RECORD = "platform.record_client_request_withdrawal(platform.messaging_jobs)"
MATCH = "platform.client_withdrawal_turn(platform.messaging_jobs)"
REPLAY = "platform.client_withdrawal_turn_replay(uuid,bytea)"
INGEST = "platform.telegram_ingest_own_text(text,jsonb,uuid)"
PROCESS = "platform.quote_process_inbox(uuid,uuid)"
BASIS = "platform.approval_basis(app.service_requests)"
VALIDITY = "platform.approval_validity(app.approval_requests,app.service_requests,timestamptz)"
OPEN = "platform.approval_open_scoped(app.service_requests,uuid,text)"
REVISE = "platform.service_request_revise_scoped(app.conversations,uuid,uuid,uuid,text,jsonb)"
IMMUTABLE = "platform.owner_decision_immutable()"
NONFUNCTION = "a7d5a42f6e1eac8ce21e64dfd585180997e615a2b4f691e734d7ff788e4fb20b"

COLUMNS = {
    "platform.inbox_events": (
        "client_withdrawal_complete",
        "client_reprice_size_mm",
        "client_reprice_request_id",
        "client_reprice_revision",
        "client_withdrawal_request_id",
        "client_withdrawal_request_revision",
        "client_withdrawal_source_version",
        "client_withdrawal_size_mm",
    ),
    "platform.messaging_jobs": ("client_withdrawal_claim_hash",),
    "app.approval_requests": (
        "client_withdrawal_inbox_id",
        "client_withdrawal_message_id",
        "client_withdrawal_source_version",
        "client_withdrawn_at",
    ),
}

DDL = (
    """ALTER TABLE platform.inbox_events
        ADD COLUMN client_withdrawal_complete boolean,
        ADD COLUMN client_reprice_size_mm integer CHECK(client_reprice_size_mm>0),
        ADD COLUMN client_reprice_request_id uuid,
        ADD COLUMN client_reprice_revision bigint CHECK(client_reprice_revision>1),
        ADD COLUMN client_withdrawal_request_id uuid,
        ADD COLUMN client_withdrawal_request_revision bigint CHECK(client_withdrawal_request_revision>0),
        ADD COLUMN client_withdrawal_source_version text CHECK(client_withdrawal_source_version ~ '^[a-f0-9]{64}$'),
        ADD COLUMN client_withdrawal_size_mm integer CHECK(client_withdrawal_size_mm>0),
        ADD CONSTRAINT client_reprice_revision_check CHECK (
          (client_reprice_request_id IS NULL)=(client_reprice_revision IS NULL)
          AND (client_reprice_revision IS NULL OR client_reprice_size_mm IS NOT NULL)),
        ADD CONSTRAINT client_withdrawal_request_check CHECK (
          num_nonnulls(client_withdrawal_request_id,client_withdrawal_request_revision,
            client_withdrawal_source_version) IN (0,3)
          AND CASE WHEN client_withdrawal_request_id IS NULL THEN client_withdrawal_size_mm IS NULL
            ELSE client_withdrawal_complete IS NOT NULL AND provider='TELEGRAM'
              AND status='PROCESSED' AND result_code='PROCESSED' END)""",
    """CREATE INDEX client_request_withdrawal_latest ON platform.inbox_events
        (workspace_id,client_withdrawal_request_id,completed_at DESC,id DESC)
        WHERE client_withdrawal_request_id IS NOT NULL""",
    """ALTER TABLE platform.messaging_jobs ADD COLUMN client_withdrawal_claim_hash bytea,
        ADD CONSTRAINT client_withdrawal_turn_claim_check CHECK (client_withdrawal_claim_hash IS NULL OR (
          kind='PROCESS_TURN' AND step IN ('TEST_CONSUME','GUARDED_TEXT','ESCALATE_OWNER')
          AND status='SUCCEEDED' AND turn_outcome IS NOT DISTINCT FROM 'OBSERVED'
          AND accepted_quote_claim_hash IS NULL AND octet_length(client_withdrawal_claim_hash)=32))""",
    """ALTER TABLE app.approval_requests
        ADD COLUMN client_withdrawal_inbox_id uuid,
        ADD COLUMN client_withdrawal_message_id uuid,
        ADD COLUMN client_withdrawal_source_version text CHECK(client_withdrawal_source_version ~ '^[a-f0-9]{64}$'),
        ADD COLUMN client_withdrawn_at timestamptz CHECK(isfinite(client_withdrawn_at)),
        ADD CONSTRAINT approval_client_withdrawal_check CHECK (
          num_nonnulls(client_withdrawal_inbox_id,client_withdrawal_message_id,
            client_withdrawal_source_version,client_withdrawn_at) IN (0,4))""",
    """CREATE UNIQUE INDEX approval_client_withdrawal_inbox
        ON app.approval_requests(workspace_id,client_withdrawal_inbox_id)
        WHERE client_withdrawal_inbox_id IS NOT NULL""",
    """ALTER TABLE app.approval_requests DROP CONSTRAINT approval_requests_check1,
        ADD CONSTRAINT approval_requests_check1 CHECK (
          (retired_at IS NULL)=(retired_reason IS NULL) AND CASE
            WHEN client_withdrawn_at IS NULL THEN (retired_at IS NULL)=(retired_by IS NULL)
            ELSE retired_by IS NULL AND (retired_reason IS NULL OR retired_reason='STALE') END)""",
)

# NULL means the whole text does not establish a withdrawal. False means it
# establishes one and also contains a separate question for the normal Turn.
FORM_SQL = r"""CREATE FUNCTION platform.client_withdrawal_form(p_text text)
RETURNS boolean LANGUAGE plpgsql IMMUTABLE SET search_path=pg_catalog,pg_temp AS $$
DECLARE normalized text; tail text;
BEGIN
  normalized:=btrim(regexp_replace(lower(p_text COLLATE pg_catalog.pg_c_utf8),'[[:space:]]+',' ','g'));
  tail:=regexp_replace(normalized,
    '^((я )?передумала?[.!] )?(я )?(отзываю|снимаю) ((мою|свою|эту) )?заявку( на эту татуировку)?','');
  IF tail IS NOT DISTINCT FROM normalized THEN RETURN NULL; END IF;
  IF tail IN ('','.','!') OR tail ~ '^[.! ,]+(пожалуйста,? )?не записывайте меня[.!]?$'
    THEN RETURN true; END IF;
  IF tail ~ '^[.!] ((а|ещё) )?(где|как|когда|сколько|во сколько|по какому адресу|какие|какая|какой|можно ли|у вас) [^.!?«»"“”]+[?]$'
    AND tail COLLATE pg_catalog.pg_c_utf8 !~ '\m(заявк|отзыв|отозв|отмен|передум|запис|вместо|кроме|точнее)[[:alpha:]]*\M'
    THEN RETURN false; END IF;
  RETURN NULL;
END $$"""

REPRICE_SIZE_SQL = """CREATE FUNCTION platform.client_reprice_size_mm(p_text text)
RETURNS integer LANGUAGE plpgsql IMMUTABLE SET search_path=pg_catalog,pg_temp AS $$
DECLARE normalized text; clauses text[]; size_clause text; measurement text;
  reprice constant text:=
    '^(прошу (пересчитать цену|рассчитать новую цену)|пересчитайте цену)( по (этой|моей|своей) заявке)?[.!]?$';
BEGIN
  normalized:=btrim(regexp_replace(lower(p_text COLLATE pg_catalog.pg_c_utf8),'[[:space:]]+',' ','g'));
  normalized:=regexp_replace(normalized,'^хочу продолжить (работу )?по (этой|моей|своей) заявке[.!] ','');
  clauses:=regexp_split_to_array(normalized,'[,!.] ');
  IF cardinality(clauses) IS DISTINCT FROM 2 THEN RETURN NULL; END IF;
  size_clause:=CASE WHEN clauses[1] ~ reprice THEN clauses[2] WHEN clauses[2] ~ reprice THEN clauses[1] END;
  measurement:=regexp_replace(size_clause,'^(новый размер|(меняю|исправляю) размер на) ','');
  IF measurement IS NOT DISTINCT FROM size_clause THEN RETURN NULL; END IF;
  RETURN platform.price_size_mm(rtrim(measurement,'.!'));
END $$"""

LATEST_SQL = """CREATE FUNCTION platform.client_request_last_withdrawal(d app.service_requests)
RETURNS platform.inbox_events LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
  SELECT i.* FROM platform.inbox_events i
  WHERE (i.workspace_id,i.client_withdrawal_request_id)=(d.workspace_id,d.id)
  ORDER BY i.completed_at DESC,i.id DESC LIMIT 1
$$"""

REPRICE_SOURCE_SQL = """CREATE FUNCTION platform.client_reprice_source(
  d app.service_requests, fact jsonb, unassigned boolean
) RETURNS uuid LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
  SELECT i.id FROM platform.client_request_last_withdrawal(d) prior
  JOIN app.conversations c ON (c.workspace_id,c.business_id,c.id,c.client_id)
    =(d.workspace_id,d.business_id,d.conversation_id,d.client_id)
  JOIN app.client_identities identity ON (identity.workspace_id,identity.id,identity.client_id)
    =(c.workspace_id,c.identity_id,c.client_id)
  JOIN app.messages m ON (m.workspace_id,m.id,m.conversation_id,m.connection_id)
    =(c.workspace_id,(fact->'source'->>'message_id')::uuid,c.id,c.connection_id)
  JOIN platform.inbox_events i ON (i.workspace_id,i.message_id,i.connection_id)
    =(m.workspace_id,m.id,m.connection_id)
  WHERE d.revision>prior.client_withdrawal_request_revision AND fact->>'field'='approximate_size'
    AND fact->>'conflict'='false' AND m.direction='INBOUND' AND m.content_type='TEXT'
    AND m.version=1 AND m.media_group_id IS NULL AND m.occurred_at>prior.completed_at
    AND i.received_at>prior.completed_at AND i.status='PROCESSED' AND i.result_code='PROCESSED'
    AND (identity.provider,identity.external_user_id)=('TELEGRAM',i.normalized_event->>'sender_id')
    AND i.provider='TELEGRAM' AND m.text=i.normalized_event->>'text'
    AND (m.provider_chat_id,m.provider_message_id)
      =(i.normalized_event->>'chat_id',i.normalized_event->>'message_id')
    AND i.client_reprice_size_mm=platform.price_size_mm(fact->>'value')
    AND i.client_reprice_size_mm IS DISTINCT FROM prior.client_withdrawal_size_mm
    AND CASE WHEN unassigned THEN i.client_reprice_request_id IS NULL
      ELSE (i.client_reprice_request_id,i.client_reprice_revision)=(d.id,d.revision) END
    AND platform.intake_source_current(d.workspace_id,d.business_id,d.conversation_id,d.client_id,fact->'source')
    AND NOT EXISTS(SELECT 1 FROM platform.message_material_targets target
      WHERE (target.workspace_id,target.message_id)=(m.workspace_id,m.id)
        AND ((target.connection_id,target.conversation_id,target.client_id)
          IS DISTINCT FROM (c.connection_id,c.id,c.client_id)
          OR target.max_edit_at IS NOT NULL OR target.undated_seen OR target.deleted))
    -- This wording names the ongoing work only in a one-work dialogue at receipt.
    AND NOT EXISTS(SELECT 1 FROM app.service_requests other
      WHERE (other.workspace_id,other.business_id,other.conversation_id,other.client_id)
        =(d.workspace_id,d.business_id,d.conversation_id,d.client_id)
        AND other.id<>d.id AND other.created_at<=i.completed_at)
$$"""

RECORD_SQL = """CREATE FUNCTION platform.record_client_request_withdrawal(j platform.messaging_jobs)
RETURNS void LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE i platform.inbox_events%ROWTYPE; c app.conversations%ROWTYPE; m app.messages%ROWTYPE;
  d app.service_requests%ROWTYPE; a app.approval_requests%ROWTYPE; effective jsonb;
  source_version text; mark_approval boolean;
BEGIN
  -- The enclosing Inbox command holds the configuration, channel and conversation
  -- locks and has processed this exact job under a live worker claim.
  SELECT * INTO i FROM platform.inbox_events
    WHERE (workspace_id,id,connection_id,provider,status,result_code)
      =(j.workspace_id,j.inbox_id,j.connection_id,'TELEGRAM','PROCESSED','PROCESSED')
    AND client_withdrawal_complete IS NOT NULL AND client_withdrawal_request_id IS NULL;
  IF NOT FOUND OR current_database()<>'asm_test' THEN RETURN; END IF;
  SELECT * INTO m FROM app.messages
    WHERE (workspace_id,id,connection_id,provider_chat_id,provider_message_id,direction,content_type,version)
      =(i.workspace_id,i.message_id,i.connection_id,i.normalized_event->>'chat_id',
        i.normalized_event->>'message_id','INBOUND','TEXT',1)
    AND media_group_id IS NULL AND text=i.normalized_event->>'text';
  IF NOT FOUND THEN RETURN; END IF;
  SELECT conv.* INTO c FROM app.conversations conv
    JOIN app.client_identities identity ON (identity.workspace_id,identity.id,identity.client_id)
      =(conv.workspace_id,conv.identity_id,conv.client_id)
    JOIN app.channel_connections channel ON (channel.workspace_id,channel.business_id,channel.id)
      =(conv.workspace_id,conv.business_id,conv.connection_id)
    JOIN platform.channel_routes route ON (route.workspace_id,route.connection_id,route.provider,route.bot_identity,route.route_key)
      =(channel.workspace_id,channel.id,channel.provider,channel.bot_identity,channel.external_connection_id)
    WHERE (conv.workspace_id,conv.id,conv.connection_id,conv.provider_chat_id)
      =(m.workspace_id,m.conversation_id,m.connection_id,m.provider_chat_id)
      AND (channel.provider,channel.status,channel.bot_identity,channel.external_connection_id)
        =(i.provider,'ACTIVE',i.bot_identity,i.external_connection_id)
      AND (identity.provider,identity.external_user_id)=(i.provider,i.normalized_event->>'sender_id');
  IF NOT FOUND THEN RETURN; END IF;
  effective:=platform.message_effective(m.workspace_id,m.id);
  IF effective->>'state' IS DISTINCT FROM 'VISIBLE' OR effective->>'text' IS DISTINCT FROM m.text
    OR platform.client_withdrawal_form(effective->>'text') IS DISTINCT FROM i.client_withdrawal_complete
    OR EXISTS(SELECT 1 FROM platform.message_material_targets target
      WHERE (target.workspace_id,target.message_id)=(c.workspace_id,m.id)
        AND ((target.connection_id,target.conversation_id,target.client_id)
          IS DISTINCT FROM (c.connection_id,c.id,c.client_id)
          OR target.max_edit_at IS NOT NULL OR target.undated_seen OR target.deleted))
    THEN RETURN; END IF;

  -- A generic reference to the work is only sufficient in a one-work dialogue.
  -- Include other drafts even when they have no pending Approval.
  SELECT draft.* INTO d FROM app.service_requests draft
    WHERE (draft.workspace_id,draft.business_id,draft.conversation_id,draft.client_id)
      =(c.workspace_id,c.business_id,c.id,c.client_id)
    AND NOT EXISTS(SELECT 1 FROM app.service_requests other
      WHERE (other.workspace_id,other.business_id,other.conversation_id,other.client_id)
        =(draft.workspace_id,draft.business_id,draft.conversation_id,draft.client_id)
        AND other.id<>draft.id) FOR SHARE OF draft;
  IF NOT FOUND OR d.intent_message_id=m.id OR i.received_at<d.created_at
    OR m.occurred_at<date_trunc('second',d.created_at)
    OR EXISTS(SELECT 1 FROM app.quote_acceptances accepted
      WHERE (accepted.workspace_id,accepted.request_id)=(d.workspace_id,d.id))
    THEN RETURN; END IF;

  -- Delayed statements cannot override a newer withdrawal or a saved client reprice.
  IF EXISTS(SELECT 1 FROM platform.inbox_events prior JOIN app.messages p
      ON (p.workspace_id,p.id,p.conversation_id,p.connection_id)
        =(prior.workspace_id,prior.message_id,c.id,c.connection_id)
    WHERE prior.workspace_id=d.workspace_id
      AND d.id IN (prior.client_withdrawal_request_id,prior.client_reprice_request_id)
      AND (i.received_at<=prior.received_at OR (m.occurred_at,m.provider_message_id::numeric)
        <=(p.occurred_at,p.provider_message_id::numeric))) THEN RETURN; END IF;

  SELECT approval.* INTO a FROM app.approval_requests approval
    WHERE (approval.workspace_id,approval.business_id,approval.conversation_id,approval.client_id,
           approval.request_id,approval.request_revision)
      =(d.workspace_id,d.business_id,d.conversation_id,d.client_id,d.id,d.revision)
      AND approval.retired_at IS NULL AND approval.action='PREPARE_QUOTE'
    FOR UPDATE OF approval;
  IF EXISTS(SELECT 1 FROM app.owner_decisions decision
      WHERE (decision.workspace_id,decision.approval_id)=(a.workspace_id,a.id))
    THEN RETURN; END IF;
  mark_approval:=a.id IS NOT NULL AND platform.approval_validity(a,d,clock_timestamp())='CURRENT';
  IF j.lease_until<=clock_timestamp() THEN RAISE EXCEPTION 'STALE_CLAIM' USING ERRCODE='P2001'; END IF;
  source_version:=platform.quote_hash(jsonb_build_array(m.version,effective));
  UPDATE platform.inbox_events SET
    client_withdrawal_request_id=d.id,client_withdrawal_request_revision=d.revision,
    client_withdrawal_source_version=source_version,client_withdrawal_size_mm=(
      SELECT platform.price_size_mm(f.value->>'value') FROM jsonb_array_elements(d.facts) f(value)
      WHERE f.value->>'field'='approximate_size')
    WHERE (workspace_id,id)=(i.workspace_id,i.id);
  IF mark_approval THEN
    UPDATE app.approval_requests SET
      client_withdrawal_inbox_id=i.id,client_withdrawal_message_id=m.id,
      client_withdrawal_source_version=source_version,client_withdrawn_at=i.completed_at
      WHERE (workspace_id,id)=(a.workspace_id,a.id);
  END IF;
END $$"""

MATCH_SQL = """CREATE FUNCTION platform.client_withdrawal_turn(j platform.messaging_jobs)
RETURNS boolean LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
  SELECT coalesce(bool_and((
    i.client_withdrawal_complete IS TRUE AND i.provider='TELEGRAM' AND d.id IS NOT NULL AND m.version=1
    AND i.client_withdrawal_source_version=platform.quote_hash(
      jsonb_build_array(m.version,platform.message_effective(m.workspace_id,m.id)))
  ) IS TRUE),false)
  FROM app.conversation_turns t
  JOIN app.conversations c ON (c.workspace_id,c.id,c.connection_id)=(t.workspace_id,t.conversation_id,t.connection_id)
  JOIN app.conversation_turn_messages member ON (member.workspace_id,member.turn_id)=(t.workspace_id,t.id)
  JOIN app.messages m ON (m.workspace_id,m.id,m.conversation_id,m.connection_id)
    =(member.workspace_id,member.message_id,c.id,c.connection_id)
  LEFT JOIN platform.inbox_events i ON (i.workspace_id,i.id,i.message_id,i.connection_id)
    =(member.workspace_id,member.origin_inbox_id,m.id,c.connection_id)
  LEFT JOIN app.service_requests d ON (d.workspace_id,d.id,d.business_id,d.conversation_id,d.client_id)
    =(c.workspace_id,i.client_withdrawal_request_id,c.business_id,c.id,c.client_id)
  WHERE (t.workspace_id,t.id,t.revision,t.connection_id)=(j.workspace_id,j.turn_id,j.turn_revision,j.connection_id)
    AND t.state='READY' AND t.control_generation=c.control_generation
    AND current_database()='asm_test'
$$"""

REPLAY_SQL = """CREATE FUNCTION platform.client_withdrawal_turn_replay(p_job uuid,p_claim_hash bytea)
RETURNS jsonb LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
  SELECT jsonb_build_object('code','CLIENT_WITHDRAWAL_TURN')
    FROM platform.messaging_jobs
    WHERE id=p_job AND client_withdrawal_claim_hash=p_claim_hash
$$"""


def previous_sql():
    from pathlib import Path

    from alembic.script import ScriptDirectory

    scripts = op.get_context().script or ScriptDirectory(str(Path(__file__).resolve().parents[1]))
    previous = scripts.get_revision(down_revision).module
    profile, sql, callers, replace = previous.previous_sql()
    sql, definitions = previous.schema_sql(profile, sql, callers, replace)
    inbox = scripts.get_revision("0030").module.FUNCTIONS
    approval = scripts.get_revision("0028").module.FUNCTIONS
    intents = {
        signature: body
        for signature, body, _ in scripts.get_revision("0031").module._agent_shared_bodies()
    }
    original = {
        previous.ENQUEUE: definitions[previous.ENQUEUE],
        INGEST: inbox[INGEST],
        PROCESS: inbox[PROCESS],
        BASIS: approval[BASIS],
        VALIDITY: approval[VALIDITY],
        OPEN: intents[OPEN],
        REVISE: intents[REVISE],
        IMMUTABLE: approval[IMMUTABLE],
    }
    for signature, definition in original.items():
        digest = hashlib.sha256(definition.split("$$")[1].encode()).hexdigest()
        assert f"('{signature}','{digest}'" in sql, signature
    return previous, sql, {name: definitions[name] for name in callers}, original, replace


def inbox_sql(original, replace):
    ingest = replace(
        original[INGEST],
        "result jsonb; recorded_at",
        "result jsonb; withdrawal boolean; reprice_size integer; recorded_at",
    )
    ingest = replace(
        ingest,
        "          r:=platform.quote_reply_snapshot",
        """          withdrawal:=platform.client_withdrawal_form(p->'legacy_v1'->'event'->>'text');
          reprice_size:=platform.client_reprice_size_mm(p->'legacy_v1'->'event'->>'text');
          r:=platform.quote_reply_snapshot""",
    )
    ingest = replace(
        ingest,
        "      RETURN result;",
        """      IF (withdrawal IS NOT NULL OR reprice_size IS NOT NULL)
        AND (result->>'code',result->>'result_code',
        (result->>'workspace_id')::uuid,(result->>'connection_id')::uuid)
        =('ACCEPTED','QUEUED',bound.workspace_id,bound.connection_id) THEN
        UPDATE platform.inbox_events SET (client_withdrawal_complete,client_reprice_size_mm)
          =(withdrawal,reprice_size)
          WHERE (workspace_id,id,connection_id)=(bound.workspace_id,(result->>'inbox_id')::uuid,bound.connection_id);
      END IF;
      RETURN result;""",
    )
    process = replace(
        original[PROCESS],
        "owners uuid[]; owner_id uuid; queued record;",
        "owners uuid[]; owner_id uuid; queued record; withdrawal boolean;",
    )
    process = replace(
        process,
        "SELECT normalized_event INTO STRICT e FROM platform.inbox_events",
        "SELECT normalized_event,client_withdrawal_complete INTO STRICT e,withdrawal FROM platform.inbox_events",
    )
    process = replace(
        process,
        "          END LOOP;\n          PERFORM 1 FROM app.businesses",
        """          END LOOP;
        END IF;
        IF c.id IS NOT NULL AND (owners IS NOT NULL OR withdrawal IS NOT NULL) THEN
          PERFORM 1 FROM app.businesses""",
    )
    process = replace(
        process,
        "      result:=platform.messaging_process_inbox(p_job,p_claim);",
        """      result:=platform.messaging_process_inbox(p_job,p_claim);
      IF c.id IS NOT NULL AND withdrawal IS NOT NULL AND result->>'code'='PROCESSED' THEN
        PERFORM platform.record_client_request_withdrawal(j);
      END IF;""",
    )
    return {INGEST: ingest, PROCESS: process}


def enqueue_sql(sql, replace):
    sql = replace(sql, "accepted jsonb;", "accepted jsonb; withdrawn boolean;")
    sql = sql.replace(
        "platform.accepted_quote_turn_replay(p_job,claim_hash)",
        "coalesce(platform.accepted_quote_turn_replay(p_job,claim_hash),"
        "\n            platform.client_withdrawal_turn_replay(p_job,claim_hash))",
    )
    sql = replace(
        sql,
        "        IF NOT platform.accepted_quote_turn(j) THEN",
        """        withdrawn:=platform.client_withdrawal_turn(j);
        IF NOT withdrawn AND NOT platform.accepted_quote_turn(j) THEN""",
    )
    return replace(
        sql,
        """          accepted_quote_claim_hash=CASE WHEN next_job IS NULL THEN claim_hash END WHERE id=j.id;
        RETURN CASE WHEN next_job IS NULL THEN jsonb_build_object('code','ACCEPTED_QUOTE_TURN')""",
        """          accepted_quote_claim_hash=CASE WHEN next_job IS NULL AND NOT withdrawn THEN claim_hash END,
          client_withdrawal_claim_hash=CASE WHEN withdrawn THEN claim_hash END WHERE id=j.id;
        RETURN CASE WHEN withdrawn THEN jsonb_build_object('code','CLIENT_WITHDRAWAL_TURN')
          WHEN next_job IS NULL THEN jsonb_build_object('code','ACCEPTED_QUOTE_TURN')""",
    )


def schema_sql(previous, profile, callers, original, replace):
    existing = inbox_sql(original, replace) | {
        BASIS: replace(
            original[BASIS],
            "      material:=platform.service_assessment_material(p_draft);",
            """      IF (platform.client_request_last_withdrawal(p_draft)).id IS NOT NULL
        AND NOT EXISTS(SELECT 1 FROM jsonb_array_elements(p_draft.facts) f(value)
          WHERE f.value->>'field'='approximate_size'
            AND platform.client_reprice_source(p_draft,f.value,false) IS NOT NULL)
        THEN RETURN NULL; END IF;
      material:=platform.service_assessment_material(p_draft);""",
        ),
        VALIDITY: replace(
            original[VALIDITY],
            "      IF p.expires_at<=moment THEN RETURN 'EXPIRED'; END IF;",
            """      IF p.client_withdrawn_at IS NOT NULL THEN RETURN 'STALE'; END IF;
      IF p.expires_at<=moment THEN RETURN 'EXPIRED'; END IF;""",
        ),
        OPEN: replace(
            original[OPEN],
            "SET retired_at=moment,retired_reason=validity,retired_by=actor",
            """SET retired_at=moment,retired_reason=validity,
          retired_by=CASE WHEN p.client_withdrawn_at IS NULL THEN actor END""",
        ),
        REVISE: replace(
            original[REVISE],
            "        effect:='REVISE';",
            """        -- Bind the verified client message to this saved size revision exactly once.
        IF p_actor IS NOT NULL AND selected_field='approximate_size' THEN
          UPDATE platform.inbox_events SET (client_reprice_request_id,client_reprice_revision)
            =(draft.id,draft.revision)
            WHERE (workspace_id,id)=(draft.workspace_id,platform.client_reprice_source(draft,fact,true))
              AND client_reprice_request_id IS NULL;
        END IF;
        effect:='REVISE';""",
        ),
        IMMUTABLE: replace(
            original[IMMUTABLE],
            "        IF OLD.retired_at IS NULL AND NEW.retired_at IS NOT NULL",
            """        IF OLD.retired_at IS NULL AND OLD.client_withdrawn_at IS NULL AND NEW.client_withdrawn_at IS NOT NULL
          AND current_setting('asm.actor_kind',true)='worker_job'
          AND current_setting('asm.workspace_id',true)=OLD.workspace_id::text
          AND current_setting('asm.context_xid',true)=pg_current_xact_id_if_assigned()::text
          AND (to_jsonb(NEW)-ARRAY['client_withdrawal_inbox_id','client_withdrawal_message_id',
            'client_withdrawal_source_version','client_withdrawn_at'])
            =(to_jsonb(OLD)-ARRAY['client_withdrawal_inbox_id','client_withdrawal_message_id',
            'client_withdrawal_source_version','client_withdrawn_at'])
          AND EXISTS(SELECT 1 FROM platform.messaging_jobs j JOIN platform.inbox_events i
            ON (i.workspace_id,i.id,i.connection_id)=(j.workspace_id,j.inbox_id,j.connection_id)
            WHERE (i.workspace_id,i.id,i.message_id)=(OLD.workspace_id,NEW.client_withdrawal_inbox_id,NEW.client_withdrawal_message_id)
              AND i.client_withdrawal_complete IS NOT NULL AND i.result_code='PROCESSED'
              AND (i.client_withdrawal_request_id,i.client_withdrawal_request_revision,
                i.client_withdrawal_source_version,i.completed_at)=(OLD.request_id,OLD.request_revision,
                NEW.client_withdrawal_source_version,NEW.client_withdrawn_at)
              AND j.kind='PROCESS_INBOX' AND j.status='SUCCEEDED'
              AND j.id::text=current_setting('asm.job_id',true)) THEN RETURN NEW; END IF;
        IF OLD.retired_at IS NULL AND NEW.retired_at IS NOT NULL""",
        ),
        previous.ENQUEUE: enqueue_sql(original[previous.ENQUEUE], replace),
    }
    existing = {
        name: sql.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1)
        for name, sql in existing.items()
    }
    definitions = existing | {
        FORM: FORM_SQL,
        LATEST: LATEST_SQL,
        REPRICE_SIZE: REPRICE_SIZE_SQL,
        REPRICE_SOURCE: REPRICE_SOURCE_SQL,
        RECORD: RECORD_SQL,
        MATCH: MATCH_SQL,
        REPLAY: REPLAY_SQL,
    }
    new_callers = {
        name: sql.replace(previous.PROFILE, PROFILE).replace("'0058'", "'0059'")
        for name, sql in callers.items()
    }
    rows = []
    for signature, sql in ({previous.PROFILE: profile} | new_callers | definitions).items():
        header, body, _ = sql.split("$$")
        prior = re.search(r"\('" + re.escape(signature) + r"',[a-f0-9'\w,]+\),", profile)
        if prior is not None:
            profile = replace(profile, prior[0], "")
        language = "plpgsql" if "LANGUAGE plpgsql" in header else "sql"
        definer = str("SECURITY DEFINER" in header).lower()
        volatility = "i" if " IMMUTABLE " in header else "s" if " STABLE " in header else "v"
        allowed = str(prior is not None and prior[0].endswith(",true),")).lower()
        digest = hashlib.sha256(body.encode()).hexdigest()
        rows.append(f"('{signature}','{digest}','{language}',{definer},'{volatility}',{allowed})")
    profile = replace(profile, previous.PROFILE, PROFILE)
    profile = profile.replace(" AS (VALUES ", " AS (VALUES " + ",\n".join(rows) + ",\n", 1)
    profile = replace(profile, "FROM functions)=601", "FROM functions)=609")
    profile = replace(profile, "FROM expected)=600", "FROM expected)=608")
    for table, added_columns in COLUMNS.items():
        columns = re.search(r"\('" + re.escape(table) + r"',ARRAY\[[^\]]+\]::text\[\]\)", profile)[
            0
        ]
        extra = "," + ",".join(repr(column) for column in added_columns)
        profile = replace(profile, columns, columns.replace("]::text[]", extra + "]::text[]"))
    profile = replace(profile, previous.NONFUNCTION, NONFUNCTION)
    return profile.replace("'0058'", "'0059'"), definitions | new_callers


def upgrade():
    profile, definitions = schema_sql(*previous_sql())
    for sql in (*DDL, *definitions.values(), profile):
        op.execute(sql)
    for signature in (FORM, LATEST, REPRICE_SIZE, REPRICE_SOURCE, RECORD, MATCH, REPLAY, PROFILE):
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC,asm_runtime")


def downgrade():
    _, _, callers, original, _ = previous_sql()
    op.execute("LOCK TABLE platform.inbox_events,app.approval_requests IN ACCESS EXCLUSIVE MODE")
    op.execute("""DO $$ BEGIN
        IF EXISTS(SELECT 1 FROM platform.inbox_events WHERE client_withdrawal_request_id IS NOT NULL) THEN
          RAISE EXCEPTION 'CLIENT_REQUEST_WITHDRAWAL_HISTORY_PRESENT' USING ERRCODE='23514';
        END IF;
      END $$""")
    for sql in (*callers.values(), *original.values()):
        op.execute(sql.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1))
    for signature in (PROFILE, REPLAY, MATCH, RECORD, REPRICE_SOURCE, REPRICE_SIZE, LATEST, FORM):
        op.execute(f"DROP FUNCTION {signature}")
    op.execute("""ALTER TABLE app.approval_requests DROP CONSTRAINT approval_requests_check1,
        ADD CONSTRAINT approval_requests_check1 CHECK (
          (retired_at IS NULL)=(retired_reason IS NULL) AND (retired_at IS NULL)=(retired_by IS NULL))""")
    for table, columns in COLUMNS.items():
        op.execute(
            f"ALTER TABLE {table} " + ", ".join(f"DROP COLUMN {column}" for column in columns)
        )
