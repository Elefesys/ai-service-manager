"""Expose the stale AI generation of a claimed V2 test consumer."""

from alembic import op

revision = "0064"
down_revision = "0063"
branch_labels = None
depends_on = None

PROFILE = "platform.stale_ai_generation_schema_profile()"
TURN_EXECUTE = "platform.turn_execute(uuid,uuid)"
SNAPSHOT = "          RETURN input || jsonb_build_object('code','SNAPSHOT','job_id',j.id);"

# The 0013 work-replay replacement is the body installed at 0063.
# Retain its exact source for both SQL-only upgrade and downgrade.
ORIGINAL_TURN_EXECUTE = r"""CREATE OR REPLACE FUNCTION platform.turn_execute(p_job uuid,p_claim uuid) RETURNS jsonb
      LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      DECLARE native_saved jsonb; j platform.messaging_jobs%ROWTYPE; t app.conversation_turns%ROWTYPE; input jsonb; outcome text;
      BEGIN
        SELECT platform.human_context_work_lookup(p_job,p_claim) INTO native_saved; IF native_saved IS NOT NULL THEN RETURN native_saved; END IF;
        j:=platform.messaging_guard(p_job,p_claim);
        IF j.kind<>'PROCESS_TURN' OR j.step NOT IN ('GROUP','MEDIA','TEST_CONSUME') THEN RAISE EXCEPTION 'INVALID_INPUT' USING ERRCODE='P2001'; END IF;
        IF j.step='TEST_CONSUME' THEN PERFORM platform.human_context_test_prelock(j); END IF;
        PERFORM platform.turn_preflight(j,false,false);
        PERFORM platform.messaging_guard(p_job,p_claim);
        IF platform.turn_supersede(j) THEN
          RETURN jsonb_build_object('code','SUPERSEDED','job_id',j.id,'turn_id',j.turn_id,'turn_revision',j.turn_revision);
        END IF;
        SELECT * INTO STRICT t FROM app.conversation_turns WHERE workspace_id=j.workspace_id AND id=j.turn_id;
        IF j.step='TEST_CONSUME' THEN
          IF t.state<>'READY' THEN RAISE EXCEPTION 'INVALID_INPUT' USING ERRCODE='P2001'; END IF;
          outcome:=platform.human_context_test_guard(j,j.turn_input);
          IF outcome IN ('CONTEXT_INPUT_PENDING','CONTEXT_POLICY_PAUSED','CONTEXT_CONFIRMATION_REQUIRED','CONTEXT_UNRESOLVED',
          'NEW_OBSERVATION','CONTEXT_INPUT_UNRESOLVED','CONTEXT_COVERAGE_REQUIRED','CONTEXT_TOO_LARGE') THEN
          RETURN platform.human_context_wait(j.id,p_claim,outcome); END IF;
          IF outcome<>'CURRENT' THEN
            UPDATE platform.messaging_jobs SET status='SUCCEEDED',turn_outcome=outcome,error_code=NULL,
              context_block_reason=NULL,context_wait_claim_token=NULL,context_wait_result=NULL,
              claim_token=NULL,lease_until=NULL,worker_id=NULL,completed_at=clock_timestamp(),version=version+1 WHERE id=j.id;
            RETURN jsonb_build_object('code',outcome,'job_id',j.id,'turn_id',j.turn_id,'turn_revision',j.turn_revision);
          END IF;
          input:=coalesce(j.turn_input,platform.turn_snapshot(j.workspace_id,j.turn_id));
          outcome:=platform.human_context_snapshot_check(input,'BASE');
          IF outcome IN ('CONTEXT_INPUT_PENDING','CONTEXT_POLICY_PAUSED','CONTEXT_CONFIRMATION_REQUIRED','CONTEXT_UNRESOLVED',
          'NEW_OBSERVATION','CONTEXT_INPUT_UNRESOLVED','CONTEXT_COVERAGE_REQUIRED','CONTEXT_TOO_LARGE') THEN
          RETURN platform.human_context_wait(j.id,p_claim,outcome); END IF;
          IF j.turn_input IS NULL THEN UPDATE platform.messaging_jobs SET turn_input=input,context_block_reason=NULL,
            context_wait_claim_token=NULL,context_wait_result=NULL,error_code=NULL WHERE id=j.id; END IF;
          RETURN input || jsonb_build_object('code','SNAPSHOT','job_id',j.id);
        END IF;
        IF (j.step='GROUP' AND (t.state<>'COLLECTING' OR clock_timestamp()<least(t.quiet_at,t.hard_at))) OR
          (j.step='MEDIA' AND (t.state<>'WAITING_MEDIA' OR clock_timestamp()<t.media_deadline_at)) THEN
          RAISE EXCEPTION 'INVALID_INPUT' USING ERRCODE='P2001'; END IF;
        PERFORM platform.turn_seal(j.workspace_id,t.id,coalesce(t.seal_time,least(t.quiet_at,t.hard_at)),j.correlation_id,true);
        SELECT * INTO STRICT t FROM app.conversation_turns WHERE workspace_id=j.workspace_id AND id=j.turn_id;
        outcome:=CASE WHEN t.state='WAITING_MEDIA' THEN 'WAITING_MEDIA' ELSE 'GROUPED' END;
        UPDATE platform.messaging_jobs SET status='SUCCEEDED',turn_outcome=outcome,error_code=NULL,claim_token=NULL,lease_until=NULL,worker_id=NULL,
          completed_at=clock_timestamp(),version=version+1 WHERE id=j.id;
        RETURN jsonb_build_object('code',outcome,'job_id',j.id,'turn_id',t.id,'turn_revision',t.revision);
      END $$"""

STALE_GENERATION_SNAPSHOT = """          -- Preflight holds the dialogue and Turn locks. Match the historical
          -- Resume fence independently of the dialogue's current mode.
          RETURN input || jsonb_build_object('code','SNAPSHOT','job_id',j.id)
            || CASE WHEN t.ingress_control_mode='AI' AND t.activation_fence_seq>0
                AND (t.workspace_id,t.connection_id,t.id,t.revision)
                  =(j.workspace_id,j.connection_id,j.turn_id,j.turn_revision)
                AND input @> jsonb_build_object('schema_version',2,'workspace_id',j.workspace_id,
                  'connection_id',j.connection_id,'turn_id',j.turn_id,'turn_revision',j.turn_revision,
                  'control_generation',t.control_generation)
                AND EXISTS(
                  SELECT 1 FROM app.conversations c
                  JOIN app.channel_connections cc ON (cc.workspace_id,cc.business_id,cc.id)
                    =(c.workspace_id,c.business_id,c.connection_id)
                  JOIN platform.conversation_control_receipts r ON (r.workspace_id,r.conversation_id,r.client_id)
                    =(c.workspace_id,c.id,c.client_id)
                  WHERE (c.workspace_id,c.connection_id,c.id,c.provider_chat_id)
                    =(t.workspace_id,t.connection_id,t.conversation_id,t.provider_chat_id)
                    AND (cc.human_context_policy,cc.human_context_policy_epoch)=('OFF_UNUSED',0)
                    AND (r.operation,r.accepted_mode,r.accepted_generation,r.activation_fence_seq)
                      =('RESUME','AI',t.control_generation,t.activation_fence_seq)
                    AND r.human_context_policy_epoch IS NULL
                    AND t.control_generation<c.control_generation)
                AND t.member_count>0 AND NOT EXISTS(
                  SELECT 1 FROM app.conversation_turn_messages m
                  JOIN platform.inbox_events i ON (i.workspace_id,i.id)=(m.workspace_id,m.origin_inbox_id)
                  WHERE (m.workspace_id,m.turn_id)=(t.workspace_id,t.id) AND
                    ((i.turn_control_generation,i.turn_control_mode,i.turn_activation_fence_seq)
                      IS DISTINCT FROM (t.control_generation,t.ingress_control_mode,t.activation_fence_seq)
                      OR i.turn_ingress_seq IS NULL OR i.turn_ingress_seq<=t.activation_fence_seq))
              THEN jsonb_build_object('stale_ai_generation',true) ELSE '{}'::jsonb END;"""


def previous_sql():
    from pathlib import Path

    from alembic.script import ScriptDirectory

    scripts = op.get_context().script or ScriptDirectory(str(Path(__file__).resolve().parents[1]))
    previous = scripts.get_revision(down_revision).module
    inputs = previous.previous_sql()
    profile, installed = previous.schema_sql(*inputs)
    callers = {name: sql for name, sql in installed.items() if previous.PROFILE in sql}
    return previous, profile, callers | {TURN_EXECUTE: ORIGINAL_TURN_EXECUTE}, inputs[-1]


def schema_sql(previous, profile, originals, replace):
    body_digest = previous.body_digest
    previous_digest = body_digest(profile)
    updated = {
        name: sql.replace(previous.PROFILE, PROFILE).replace("'0063'", "'0064'")
        for name, sql in originals.items()
    }
    updated[TURN_EXECUTE] = replace(originals[TURN_EXECUTE], SNAPSHOT, STALE_GENERATION_SNAPSHOT)
    for signature, sql in updated.items():
        profile = replace(
            profile,
            f"('{signature}','{body_digest(originals[signature])}',",
            f"('{signature}','{body_digest(sql)}',",
        )
    profile = replace(profile, previous.PROFILE, PROFILE)
    expected_rows = (
        "WITH expected(signature,body_hash,language,security_definer,volatility,runtime_execute) "
        "AS (VALUES "
    )
    profile = replace(
        profile,
        expected_rows,
        expected_rows + f"('{previous.PROFILE}','{previous_digest}','sql',true,'s',false),\n",
    )
    profile = replace(profile, "FROM functions)=614", "FROM functions)=615")
    profile = replace(profile, "FROM expected)=613", "FROM expected)=614")
    return profile.replace("'0063'", "'0064'"), updated


def upgrade():
    profile, updated = schema_sql(*previous_sql())
    for sql in (*updated.values(), profile):
        op.execute(sql)
    op.execute(f"REVOKE ALL ON FUNCTION {PROFILE} FROM PUBLIC,asm_runtime")


def downgrade():
    _, _, originals, _ = previous_sql()
    for sql in originals.values():
        op.execute(sql)
    op.execute(f"DROP FUNCTION {PROFILE}")
