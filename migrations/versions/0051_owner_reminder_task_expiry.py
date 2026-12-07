"""Include the stored expiry in the opt-in OWNER reminder task projection."""

import hashlib
import re

from alembic import op

revision = "0051"
down_revision = "0050"
branch_labels = None
depends_on = None

PROFILE = "platform.owner_reminder_task_expiry_schema_profile()"
LEGACY_TASKS = "platform.reminder_tasks(uuid)"
EXPIRY_TASKS = "platform.reminder_tasks(uuid,boolean)"
PAYMENT_TASKS = "platform.payment_hold_warning_tasks(uuid,uuid,uuid)"

LEGACY_WRAPPER = """CREATE OR REPLACE FUNCTION platform.reminder_tasks(p_business uuid)
    RETURNS jsonb LANGUAGE sql VOLATILE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
      SELECT platform.reminder_tasks(p_business,false)
    $$"""


def previous_sql():
    from pathlib import Path

    from alembic.script import ScriptDirectory

    scripts = op.get_context().script or ScriptDirectory(str(Path(__file__).resolve().parents[1]))
    previous = scripts.get_revision(down_revision).module
    prior, profile, callers, functions, replace = previous.previous_sql()
    replacements = (
        previous.ai_runtime,
        previous.scheduling_command,
        previous.begin_delivery,
        previous.begin_paid_delivery,
        previous.scheduling_delivery_current,
        previous.claim_confirmation,
        previous.recover_confirmation,
        previous.reschedule_confirmation,
        previous.reminder_tasks,
    )
    changed = {
        signature: change(sql, replace)
        for (signature, sql), change in zip(functions.items(), replacements, strict=True)
    }
    profile, callers = previous.schema_sql(
        prior,
        profile,
        callers,
        changed | {previous.PENDING_CONFIRMATION: previous.PENDING_CONFIRMATION_SQL},
    )
    payment = replace(
        prior.FUNCTIONS[PAYMENT_TASKS], "CREATE FUNCTION", "CREATE OR REPLACE FUNCTION"
    )
    return previous, profile, callers, changed[LEGACY_TASKS], payment, replace


def expiry_tasks(sql, replace):
    sql = replace(
        sql,
        "CREATE OR REPLACE FUNCTION platform.reminder_tasks(p_business uuid)",
        "CREATE FUNCTION platform.reminder_tasks(p_business uuid,p_include_expiry boolean)",
    )
    sql = replace(
        sql,
        "actor uuid:=nullif(current_setting('asm.actor_id',true),'')::uuid;",
        """actor uuid:=nullif(current_setting('asm.actor_id',true),'')::uuid;
      tasks jsonb;""",
    )
    sql = replace(sql, "      RETURN coalesce((", "      tasks:=coalesce((")
    sql = replace(sql, "SELECT f.id,f.due_at,", "SELECT f.id,f.due_at,f.expires_at,")
    sql = replace(sql, "SELECT r.id,r.due_at,", "SELECT r.id,r.due_at,r.expires_at,")
    sql = replace(
        sql,
        "'appointment_id',appointment_id,'assignee_user_account_id',actor)",
        "'appointment_id',appointment_id,'assignee_user_account_id',actor,'expires_at',expires_at)",
    )
    return replace(
        sql,
        "      ),'[]'::jsonb)||platform.payment_hold_warning_tasks(ws,p_business,actor);",
        """      ),'[]'::jsonb)||platform.payment_hold_warning_tasks(ws,p_business,actor);
      IF p_include_expiry THEN RETURN tasks; END IF;
      RETURN (SELECT coalesce(jsonb_agg(task-'expires_at' ORDER BY ord),'[]'::jsonb)
        FROM jsonb_array_elements(tasks) WITH ORDINALITY AS item(task,ord));""",
    )


def payment_expiry(sql, replace):
    return replace(
        sql,
        "'source_outbox_id',link_outbox_id,'assignee_user_account_id',owner_user_account_id)",
        "'source_outbox_id',link_outbox_id,'assignee_user_account_id',owner_user_account_id,'expires_at',expires_at)",
    )


def schema_sql(previous, profile, callers, definitions, replace):
    new_callers = {
        name: sql.replace(previous.PROFILE, PROFILE).replace("'0050'", "'0051'")
        for name, sql in callers.items()
    }
    rows = []
    for signature, sql in (definitions | {previous.PROFILE: profile} | new_callers).items():
        header, body, _ = sql.split("$$")
        previous_row = re.search(r"\('" + re.escape(signature) + r"',[a-f0-9'\w,]+\),", profile)
        if previous_row is not None:
            profile = replace(profile, previous_row.group(), "")
        else:
            assert signature in (previous.PROFILE, EXPIRY_TASKS), signature
        allowed = signature == EXPIRY_TASKS or (
            previous_row is not None and previous_row.group().endswith(",true),")
        )
        language = "plpgsql" if "LANGUAGE plpgsql" in header else "sql"
        rows.append(
            f"('{signature}','{hashlib.sha256(body.encode()).hexdigest()}',"
            f"'{language}',{str('SECURITY DEFINER' in header).lower()},"
            f"'{('s' if ' STABLE ' in header else 'v')}',{str(allowed).lower()})"
        )
    profile = replace(profile, previous.PROFILE, PROFILE)
    profile = profile.replace(" AS (VALUES ", " AS (VALUES " + ",\n".join(rows) + ",\n", 1)
    profile = replace(profile, "FROM functions)=556", "FROM functions)=558")
    profile = replace(profile, "FROM expected)=555", "FROM expected)=557")
    return profile.replace("'0050'", "'0051'"), new_callers


def upgrade():
    previous, profile, callers, tasks, payment, replace = previous_sql()
    definitions = {
        PAYMENT_TASKS: payment_expiry(payment, replace),
        EXPIRY_TASKS: expiry_tasks(tasks, replace),
        LEGACY_TASKS: LEGACY_WRAPPER,
    }
    profile, new_callers = schema_sql(previous, profile, callers, definitions, replace)
    for sql in (*definitions.values(), *new_callers.values(), profile):
        op.execute(sql)
    op.execute(f"REVOKE ALL ON FUNCTION {EXPIRY_TASKS} FROM PUBLIC,asm_runtime")
    op.execute(f"GRANT EXECUTE ON FUNCTION {EXPIRY_TASKS} TO asm_runtime")
    op.execute(f"REVOKE ALL ON FUNCTION {PROFILE} FROM PUBLIC,asm_runtime")


def downgrade():
    _, _, callers, tasks, payment, _ = previous_sql()
    for sql in (tasks, payment, *callers.values()):
        op.execute(sql)
    op.execute(f"DROP FUNCTION {PROFILE}")
    op.execute(f"DROP FUNCTION {EXPIRY_TASKS}")
