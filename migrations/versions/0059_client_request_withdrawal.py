"""Record authenticated client withdrawal before a pending price decision."""

import hashlib
import re

from alembic import op

revision = "0059"
down_revision = "0058"
branch_labels = None
depends_on = None

PROFILE = "platform.client_request_withdrawal_schema_profile()"
FORM = "platform.client_withdrawal_form(text)"
RECORD = "platform.record_client_request_withdrawal(platform.messaging_jobs)"
MATCH = "platform.client_withdrawal_turn(platform.messaging_jobs)"
REPLAY = "platform.client_withdrawal_turn_replay(uuid,bytea)"
INGEST = "platform.telegram_ingest_own_text(text,jsonb,uuid)"
PROCESS = "platform.quote_process_inbox(uuid,uuid)"
BASIS = "platform.approval_basis(app.service_requests)"
VALIDITY = "platform.approval_validity(app.approval_requests,app.service_requests,timestamptz)"
IMMUTABLE = "platform.owner_decision_immutable()"
NONFUNCTION = "293204a42e076acce44ab239de066fab0b826e7e361d450e47b2f158f349d6f2"

COLUMNS = {
    "platform.inbox_events": ("client_withdrawal_complete",),
    "platform.messaging_jobs": ("client_withdrawal_claim_hash",),
    "app.approval_requests": (
        "client_withdrawal_inbox_id",
        "client_withdrawal_message_id",
        "client_withdrawal_source_version",
        "client_withdrawn_at",
    ),
}

DDL = (
    "ALTER TABLE platform.inbox_events ADD COLUMN client_withdrawal_complete boolean",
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

RECORD_SQL = """CREATE FUNCTION platform.record_client_request_withdrawal(j platform.messaging_jobs)
RETURNS void LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE i platform.inbox_events%ROWTYPE; c app.conversations%ROWTYPE; m app.messages%ROWTYPE;
  d app.service_requests%ROWTYPE; a app.approval_requests%ROWTYPE; effective jsonb;
BEGIN
  -- The enclosing Inbox command holds the configuration, channel and conversation
  -- locks and has processed this exact job under a live worker claim.
  SELECT * INTO i FROM platform.inbox_events
    WHERE (workspace_id,id,connection_id,provider,status,result_code)
      =(j.workspace_id,j.inbox_id,j.connection_id,'TELEGRAM','PROCESSED','PROCESSED')
    AND client_withdrawal_complete IS NOT NULL;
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
  IF NOT FOUND OR d.intent_message_id=m.id OR EXISTS(SELECT 1 FROM app.quote_acceptances accepted
      WHERE (accepted.workspace_id,accepted.request_id)=(d.workspace_id,d.id))
    THEN RETURN; END IF;
  SELECT approval.* INTO a FROM app.approval_requests approval
    WHERE (approval.workspace_id,approval.business_id,approval.conversation_id,approval.client_id,
           approval.request_id,approval.request_revision)
      =(d.workspace_id,d.business_id,d.conversation_id,d.client_id,d.id,d.revision)
      AND approval.retired_at IS NULL AND approval.action='PREPARE_QUOTE'
      AND approval.created_at<=i.received_at AND date_trunc('second',approval.created_at)<=m.occurred_at
    FOR UPDATE OF approval;
  IF NOT FOUND OR platform.approval_validity(a,d,clock_timestamp()) IS DISTINCT FROM 'CURRENT'
    OR EXISTS(SELECT 1 FROM app.owner_decisions decision
      WHERE (decision.workspace_id,decision.approval_id)=(a.workspace_id,a.id))
    THEN RETURN; END IF;
  IF j.lease_until<=clock_timestamp() THEN RAISE EXCEPTION 'STALE_CLAIM' USING ERRCODE='P2001'; END IF;
  UPDATE app.approval_requests SET
    client_withdrawal_inbox_id=i.id,client_withdrawal_message_id=m.id,
    client_withdrawal_source_version=platform.quote_hash(jsonb_build_array(m.version,effective)),
    client_withdrawn_at=clock_timestamp()
    WHERE (workspace_id,id)=(a.workspace_id,a.id) AND client_withdrawn_at IS NULL;
END $$"""

MATCH_SQL = """CREATE FUNCTION platform.client_withdrawal_turn(j platform.messaging_jobs)
RETURNS boolean LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
  SELECT coalesce(bool_and((
    i.client_withdrawal_complete IS TRUE AND i.provider='TELEGRAM' AND a.id IS NOT NULL AND m.version=1
    AND a.client_withdrawal_source_version=platform.quote_hash(
      jsonb_build_array(m.version,platform.message_effective(m.workspace_id,m.id)))
  ) IS TRUE),false)
  FROM app.conversation_turns t
  JOIN app.conversations c ON (c.workspace_id,c.id,c.connection_id)=(t.workspace_id,t.conversation_id,t.connection_id)
  JOIN app.conversation_turn_messages member ON (member.workspace_id,member.turn_id)=(t.workspace_id,t.id)
  JOIN app.messages m ON (m.workspace_id,m.id,m.conversation_id,m.connection_id)
    =(member.workspace_id,member.message_id,c.id,c.connection_id)
  LEFT JOIN app.approval_requests a ON
    (a.workspace_id,a.client_withdrawal_inbox_id,a.client_withdrawal_message_id,a.business_id,a.conversation_id,a.client_id)
    =(member.workspace_id,member.origin_inbox_id,m.id,c.business_id,c.id,c.client_id)
  LEFT JOIN platform.inbox_events i ON (i.workspace_id,i.id,i.connection_id)
    =(a.workspace_id,a.client_withdrawal_inbox_id,c.connection_id)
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
    original = {
        previous.ENQUEUE: definitions[previous.ENQUEUE],
        INGEST: inbox[INGEST],
        PROCESS: inbox[PROCESS],
        BASIS: approval[BASIS],
        VALIDITY: approval[VALIDITY],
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
        "result jsonb; withdrawal boolean; recorded_at",
    )
    ingest = replace(
        ingest,
        "          r:=platform.quote_reply_snapshot",
        """          withdrawal:=platform.client_withdrawal_form(p->'legacy_v1'->'event'->>'text');
          r:=platform.quote_reply_snapshot""",
    )
    ingest = replace(
        ingest,
        "      RETURN result;",
        """      IF withdrawal IS NOT NULL AND (result->>'code',result->>'result_code',
        (result->>'workspace_id')::uuid,(result->>'connection_id')::uuid)
        =('ACCEPTED','QUEUED',bound.workspace_id,bound.connection_id) THEN
        UPDATE platform.inbox_events SET client_withdrawal_complete=withdrawal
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
            """      IF EXISTS(SELECT 1 FROM app.approval_requests withdrawn
        WHERE (withdrawn.workspace_id,withdrawn.request_id)=(p_draft.workspace_id,p_draft.id)
          AND withdrawn.client_withdrawn_at IS NOT NULL)
        THEN RETURN NULL; END IF;
      material:=platform.service_assessment_material(p_draft);""",
        ),
        VALIDITY: replace(
            original[VALIDITY],
            "      IF p.expires_at<=moment THEN RETURN 'EXPIRED'; END IF;",
            """      IF p.client_withdrawn_at IS NOT NULL THEN RETURN 'STALE'; END IF;
      IF p.expires_at<=moment THEN RETURN 'EXPIRED'; END IF;""",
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
    profile = replace(profile, "FROM functions)=601", "FROM functions)=606")
    profile = replace(profile, "FROM expected)=600", "FROM expected)=605")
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
    for signature in (FORM, RECORD, MATCH, REPLAY, PROFILE):
        op.execute(f"REVOKE ALL ON FUNCTION {signature} FROM PUBLIC,asm_runtime")


def downgrade():
    _, _, callers, original, _ = previous_sql()
    op.execute("LOCK TABLE app.approval_requests IN ACCESS EXCLUSIVE MODE")
    op.execute("""DO $$ BEGIN
        IF EXISTS(SELECT 1 FROM app.approval_requests WHERE client_withdrawn_at IS NOT NULL) THEN
          RAISE EXCEPTION 'CLIENT_REQUEST_WITHDRAWAL_HISTORY_PRESENT' USING ERRCODE='23514';
        END IF;
      END $$""")
    for sql in (*callers.values(), *original.values()):
        op.execute(sql.replace("CREATE FUNCTION", "CREATE OR REPLACE FUNCTION", 1))
    for signature in (PROFILE, REPLAY, MATCH, RECORD, FORM):
        op.execute(f"DROP FUNCTION {signature}")
    for table, columns in COLUMNS.items():
        op.execute(
            f"ALTER TABLE {table} " + ", ".join(f"DROP COLUMN {column}" for column in columns)
        )
