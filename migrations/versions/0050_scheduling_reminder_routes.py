"""Use the same synthetic Telegram route for selecting and reminding a visit."""

import hashlib
import re

from alembic import op

revision = "0050"
down_revision = "0049"
branch_labels = None
depends_on = None

PROFILE = "platform.scheduling_reminder_routes_schema_profile()"
RUNTIME = "platform.ai_runtime_command"
SEND = "platform.ai_delivery_begin(uuid,uuid,bigint,bigint,jsonb)"


def previous_sql():
    from pathlib import Path

    from alembic.script import ScriptDirectory

    scripts = op.get_context().script or ScriptDirectory(str(Path(__file__).resolve().parents[1]))
    prior = scripts.get_revision(down_revision).module
    before, followup, reminder, profile, callers, current, checkout, delivery, _ = (
        prior.dependencies()
    )
    changed = prior.replacements(followup, reminder, current, checkout.replace)
    profile, callers = prior.schema_sql(before, profile, callers, changed)
    scheduling = scripts.get_revision("0037").module
    intents = scripts.get_revision("0031").module
    portfolio = scripts.get_revision("0021").module
    obligation = scripts.get_revision("0038").module
    delivery_base = scripts.get_revision("0016").module
    _, payment_commands = checkout.command_changes(obligation, scheduling, delivery)
    functions = {
        f"{RUNTIME}(uuid,uuid,text,jsonb)": scheduling.conversation_functions(intents, portfolio)[
            RUNTIME
        ],
        scheduling.COMMAND: payment_commands[scheduling.COMMAND],
        SEND: delivery_base.REPLACEMENTS[SEND],
        followup.TASKS: changed[followup.TASKS],
    }
    for signature, sql in functions.items():
        digest = hashlib.sha256(sql.split("$$")[1].encode()).hexdigest()
        assert f"('{signature}','{digest}'" in profile, signature
    return prior, profile, callers, functions, checkout.replace


def ai_runtime(sql, replace):
    sql = replace(
        sql,
        """AND id=j.connection_id AND provider='CONTROLLED')) THEN""",
        """AND id=j.connection_id AND provider='CONTROLLED')
            AND NOT (cfg->>'prompt_revision'='conversation_v9'
              AND cfg->'route'->>'execution'='FAKE' AND cfg->'route'->>'adapter'='fake'
              AND cfg->'route'->>'eligibility'='EVAL_ONLY'
              AND EXISTS(SELECT 1 FROM app.channel_connections c
                JOIN platform.channel_routes route
                  ON (route.workspace_id,route.connection_id,route.provider,route.bot_identity,route.route_key)
                  =(c.workspace_id,c.id,c.provider,c.bot_identity,c.external_connection_id)
                WHERE (c.workspace_id,c.business_id,c.id,c.provider,c.status)
                  =(j.workspace_id,(fresh->'binding'->>'business_id')::uuid,j.connection_id,'TELEGRAM','ACTIVE')))) THEN""",
    )
    return replace(
        sql,
        "        ELSIF p_op='COMMIT' THEN\n",
        """        ELSIF p_op='COMMIT' THEN
          -- Telegram v9 may commit only the canonical reply produced by FINISH
          -- inside the calendar transaction, with rights observed in that unit.
          IF r.config->>'prompt_revision'='conversation_v9'
            AND EXISTS(SELECT 1 FROM app.channel_connections c WHERE (c.workspace_id,c.business_id,c.id,c.provider)
              =(r.workspace_id,r.business_id,r.connection_id,'TELEGRAM'))
            AND NOT EXISTS(SELECT 1 FROM platform.scheduling_turn_actions a
              WHERE (a.workspace_id,a.business_id,a.conversation_id,a.client_id,a.run_id)
                =(r.workspace_id,r.business_id,r.conversation_id,r.client_id,r.id)
              AND a.transaction_id=pg_current_xact_id() AND a.phase<>'DONE'
              AND a.result->'commit_reply'=p->'result') THEN
            RAISE EXCEPTION 'NOT_ALLOWED' USING ERRCODE='P2001';
          END IF;
""",
    )


def scheduling_command(sql, replace):
    sql = replace(
        sql,
        "      checkout app.payment_checkout_attempts%ROWTYPE;",
        """      checkout app.payment_checkout_attempts%ROWTYPE;
      conn app.channel_connections%ROWTYPE; job platform.messaging_jobs%ROWTYPE;
      rights platform.telegram_connection_state%ROWTYPE;
      generation bigint; version bigint; observed jsonb;""",
    )
    sql = replace(
        sql,
        """      PERFORM 1 FROM app.channel_connections c WHERE (c.workspace_id,c.business_id,c.id)
        =(r.workspace_id,r.business_id,r.connection_id) AND c.status='ACTIVE' AND c.provider='CONTROLLED' FOR SHARE;
      IF NOT FOUND THEN RAISE EXCEPTION 'NOT_ALLOWED' USING ERRCODE='P2001'; END IF;""",
        """      SELECT * INTO conn FROM app.channel_connections c WHERE (c.workspace_id,c.business_id,c.id)
        =(r.workspace_id,r.business_id,r.connection_id) AND c.status='ACTIVE' FOR SHARE;
      IF NOT FOUND OR conn.provider NOT IN ('CONTROLLED','TELEGRAM') THEN
        RAISE EXCEPTION 'NOT_ALLOWED' USING ERRCODE='P2001';
      END IF;""",
    )
    sql = replace(
        sql,
        "      IF p_stage='OPEN' THEN",
        """      IF conn.provider='TELEGRAM' THEN
        IF (r.config->'route'->>'execution',r.config->'route'->>'adapter',r.config->'route'->>'eligibility')
          IS DISTINCT FROM ('FAKE','fake','EVAL_ONLY') OR NOT EXISTS(
            SELECT 1 FROM platform.channel_routes route
            WHERE (route.workspace_id,route.connection_id,route.provider,route.bot_identity,route.route_key)
              =(conn.workspace_id,conn.id,conn.provider,conn.bot_identity,conn.external_connection_id) FOR SHARE
          ) THEN RAISE EXCEPTION 'NOT_ALLOWED' USING ERRCODE='P2001'; END IF;
        IF p_stage='OBSERVE' THEN
          IF platform.material_object(p,ARRAY['generation','version','observation']) IS NOT TRUE THEN
            RAISE EXCEPTION 'INVALID_INPUT' USING ERRCODE='P2001';
          END IF;
          generation:=(p->>'generation')::bigint;
          version:=(p->>'version')::bigint;
          job:=platform.messaging_guard(p_job,p_claim);
          IF generation IS NULL OR version IS NULL OR
            (job.telegram_probe_claim,job.telegram_probe_generation,job.telegram_probe_version)
            IS DISTINCT FROM (p_claim,generation,version) THEN
            RAISE EXCEPTION 'STALE_CLAIM' USING ERRCODE='P2001';
          END IF;
          SELECT * INTO STRICT rights FROM platform.telegram_connection_state
            WHERE (workspace_id,connection_id)=(r.workspace_id,r.connection_id) FOR UPDATE;
          IF (rights.generation,rights.observation_version) IS DISTINCT FROM (generation,version) THEN
            RETURN '{"code":"RIGHTS_REFRESH_REQUIRED"}'::jsonb;
          END IF;
          observed:=platform.telegram_save_observation(r.workspace_id,r.connection_id,generation,version,p->'observation');
          IF observed->>'code' IS DISTINCT FROM 'OBSERVED'
            OR platform.telegram_can_send(r.workspace_id,r.connection_id,r.conversation_id,true) IS NOT TRUE THEN
            RETURN '{"code":"RIGHTS_REJECTED"}'::jsonb;
          END IF;
          RETURN '{"code":"OBSERVED"}'::jsonb;
        END IF;
        IF platform.telegram_can_send(r.workspace_id,r.connection_id,r.conversation_id,true) IS NOT TRUE THEN
          RAISE EXCEPTION 'NOT_ALLOWED' USING ERRCODE='P2001';
        END IF;
      END IF;

      IF p_stage='OPEN' THEN""",
    )
    return replace(
        sql,
        "        response:=platform.ai_delivery_command(p_job,p_claim,'COMMIT'",
        """        IF conn.provider='TELEGRAM' THEN
          UPDATE platform.scheduling_turn_actions SET result=coalesce(a.result,'{}'::jsonb)
            ||jsonb_build_object('commit_reply',reply) WHERE (workspace_id,run_id)=(r.workspace_id,r.id);
        END IF;
        response:=platform.ai_delivery_command(p_job,p_claim,'COMMIT'""",
    )


def begin_delivery(sql, replace):
    sql = replace(
        sql,
        "allowed boolean; attempt uuid;",
        """allowed boolean; attempt uuid;
        rights platform.telegram_connection_state%ROWTYPE;""",
    )
    return replace(
        sql,
        "          observation:=platform.telegram_save_observation",
        """          IF r.config->>'prompt_revision'='conversation_v9' AND current_database()='asm_test'
            AND p_generation IS NOT NULL AND p_version IS NOT NULL THEN
            SELECT * INTO STRICT rights FROM platform.telegram_connection_state
              WHERE (workspace_id,connection_id)=(j.workspace_id,j.connection_id) FOR UPDATE;
            IF (rights.generation,rights.observation_version) IS DISTINCT FROM (p_generation,p_version) THEN
              -- The original Outbox is still PENDING. A fresh claim probes again.
              RETURN jsonb_build_object('code','UNAVAILABLE','status',
                platform.messaging_reschedule(j.id,'DEPENDENCY_UNAVAILABLE',true,NULL,false)->>'status');
            END IF;
          END IF;
          observation:=platform.telegram_save_observation""",
    )


def reminder_tasks(sql, replace):
    sql = replace(
        sql,
        """          FROM platform.appointment_reminders r
          WHERE (r.workspace_id,r.business_id,r.owner_user_account_id)=(ws,p_business,actor)""",
        """          FROM platform.appointment_reminders r
          JOIN app.appointments a ON (a.workspace_id,a.business_id,a.id,a.session_id,a.allocation_id,a.visit_start,a.timezone)
            =(r.workspace_id,r.business_id,r.appointment_id,r.session_id,r.allocation_id,r.visit_start,r.timezone)
          JOIN LATERAL platform.appointment_reminder_recipient(a) c
            ON (c.id,c.client_id,c.identity_id,c.connection_id,c.provider_chat_id)
            =(r.conversation_id,r.client_id,r.identity_id,r.connection_id,r.chat_id)
          WHERE (r.workspace_id,r.business_id,r.owner_user_account_id)=(ws,p_business,actor)""",
    )
    return replace(
        sql,
        """          JOIN app.channel_connections route ON (route.workspace_id,route.business_id,route.id,route.provider)
            =(ws,p_business,t.connection_id,'TELEGRAM')""",
        """          JOIN app.channel_connections route ON (route.workspace_id,route.business_id,route.id)
            =(ws,p_business,t.connection_id)
            AND (route.provider='TELEGRAM' OR
              (t.kind='APPOINTMENT' AND route.provider='CONTROLLED' AND current_database()='asm_test'))""",
    )


def schema_sql(prior, profile, callers, changed):
    new_callers = {
        name: sql.replace(prior.PROFILE, PROFILE).replace("'0049'", "'0050'")
        for name, sql in callers.items()
    }
    rows = []
    for signature, sql in (changed | {prior.PROFILE: profile} | new_callers).items():
        header, body, _ = sql.split("$$")
        previous = re.search(r"\('" + re.escape(signature) + r"',[a-f0-9'\w,]+\),", profile)
        if previous is not None:
            profile = profile[: previous.start()] + profile[previous.end() :]
        else:
            assert signature == prior.PROFILE, signature
        allow_execute = previous is not None and previous.group().endswith(",true),")
        rows.append(
            f"('{signature}','{hashlib.sha256(body.encode()).hexdigest()}',"
            f"'{('plpgsql' if 'LANGUAGE plpgsql' in header else 'sql')}',"
            f"{str('SECURITY DEFINER' in header).lower()},"
            f"'{('s' if ' STABLE ' in header else 'v')}',{str(allow_execute).lower()})"
        )
    return (
        profile.replace(prior.PROFILE, PROFILE, 1)
        .replace(" AS (VALUES ", " AS (VALUES " + ",\n".join(rows) + ",\n", 1)
        .replace("FROM functions)=554", "FROM functions)=555")
        .replace("FROM expected)=553", "FROM expected)=554")
        .replace("'0049'", "'0050'"),
        new_callers,
    )


def upgrade():
    prior, profile, callers, functions, replace = previous_sql()
    changed = {
        signature: change(sql, replace)
        for (signature, sql), change in zip(
            functions.items(),
            (ai_runtime, scheduling_command, begin_delivery, reminder_tasks),
            strict=True,
        )
    }
    new_profile, new_callers = schema_sql(prior, profile, callers, changed)
    for sql in (*changed.values(), *new_callers.values(), new_profile):
        op.execute(sql)
    op.execute(f"REVOKE ALL ON FUNCTION {PROFILE} FROM PUBLIC,asm_runtime")


def downgrade():
    _, _, callers, functions, _ = previous_sql()
    for sql in (*callers.values(), *functions.values()):
        op.execute(sql)
    op.execute(f"DROP FUNCTION {PROFILE}")
