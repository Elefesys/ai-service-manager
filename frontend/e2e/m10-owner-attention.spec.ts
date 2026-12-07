import {execFile} from 'node:child_process';
import {readFileSync, writeFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {promisify} from 'node:util';
import {expect, test, type Page} from '@playwright/test';

type Fixture = {
  login: string; workspace: string; business: string; otherBusiness: string; actor: string;
  reminder: {id: string; conversation: string; client: string; confirmation: string; expiresAt: string; visitStart: string};
  payment: {id: string; client: string; request: string; session: string; hold: string; deadline: string;
    bookingPath: string; obligationPath: string; activityPath: string};
};

const fixtureFile = process.env.ASM_BROWSER_M10_FIXTURE_FILE;
const passwordFile = process.env.ASM_BROWSER_PASSWORD_FILE;
const closed = 'Окно ответа в Telegram закрыто. Дождитесь нового сообщения клиента.';
const late = 'Срок удержания истёк.';
const timezoneId = 'Asia/Novosibirsk';
test.use({timezoneId});

async function changeFixture(fixture: Fixture, action: 'revoke' | 'restore' | 'expire' | 'restore-clock') {
  // The fixture uses a disposable TEST database. Owner requests still use the
  // running API and a browser session created through the normal login form.
  const command = `
import asyncio
import sys
from datetime import UTC
from uuid import UUID
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
sys.path.insert(0, "scripts")
from m1_3_browser_fixture import guard, target

async def change():
    workspace, actor = map(UUID, sys.argv[1:3])
    login, action = sys.argv[3:5]
    key = dict(workspace=workspace, actor=actor, login=login)
    engine = create_async_engine(target(), hide_parameters=True, connect_args={"connect_timeout": 3})
    try:
        async with engine.begin() as conn:
            await guard(conn)
            if action in ("revoke", "restore"):
                before, after = ("REVOKED", "ACTIVE") if action == "restore" else ("ACTIVE", "REVOKED")
                changed = await conn.execute(text("""
                    UPDATE platform.workspace_memberships m SET status=:after
                    FROM platform.auth_credentials c
                    WHERE m.workspace_id=:workspace AND m.user_account_id=:actor
                      AND c.user_account_id=m.user_account_id AND c.login=:login
                      AND m.role='OWNER' AND m.status=:before
                """), dict(key, before=before, after=after))
                assert changed.rowcount == 1
            else:
                # Only change the disposable fixture's already-frozen clock.
                started, ends = (await conn.execute(text("""
                    SELECT r.due_at,r.expires_at FROM platform.appointment_reminders r
                    JOIN platform.auth_credentials c ON c.user_account_id=r.owner_user_account_id
                    WHERE (r.workspace_id,r.business_id,r.id,r.owner_user_account_id)
                      =(:workspace,:business,:task,:actor) AND c.login=:login
                """), dict(key, business=UUID(sys.argv[5]), task=UUID(sys.argv[6])))).one()
                old, new = (started, ends) if action == "expire" else (ends, started)
                marker = lambda instant: f"'{instant.astimezone(UTC).isoformat()}'::timestamptz"
                statement = (await conn.execute(text("""
                    SELECT pg_get_functiondef('platform.appointment_reminder_now()'::regprocedure)
                """))).scalar_one()
                assert statement.count(marker(old)) == 1 and marker(new) not in statement
                await conn.exec_driver_sql(statement.replace(marker(old), marker(new)))
    finally:
        await engine.dispose()

asyncio.run(change())
`;
  const root = resolve(process.cwd(), '..');
  try {
    await promisify(execFile)(process.env.ASM_BROWSER_M10_PYTHON ?? resolve(root, '.venv/bin/python'),
      ['-c', command, fixture.workspace, fixture.actor, fixture.login, action, fixture.business, fixture.reminder.id],
      {cwd: root, timeout: 10_000});
  } catch {
    throw new Error(`E2E_M10_FIXTURE_CHANGE_FAILED: ${action}`);
  }
}

async function delayRead(page: Page, path: string, trigger: () => Promise<void>) {
  let release!: () => void;
  let captured!: (status: number) => void;
  let completed!: () => void;
  const wait = new Promise<void>(resolve => {release = resolve;});
  const status = new Promise<number>(resolve => {captured = resolve;});
  const finished = new Promise<void>(resolve => {completed = resolve;});
  await page.route(url => url.pathname === path, async route => {
    const response = await route.fetch();
    captured(response.status());
    await wait;
    try {
      await route.fulfill({response});
    } finally {
      completed();
    }
  }, {times: 1});
  await trigger();
  expect(await status).toBe(200);
  return async () => {release(); await finished;};
}

test('@narrow U1 shows the saved deadline and opens both original tasks', async ({page}, info) => {
  test.skip(!fixtureFile || !passwordFile, 'Requires the isolated PostgreSQL U1 fixture and browser password');
  test.setTimeout(120_000);
  const fixture = JSON.parse(readFileSync(fixtureFile!, 'utf8')) as Fixture;
  const {workspace, business, otherBusiness, login, reminder, payment} = fixture;
  expect(reminder.client).not.toBe(payment.client);
  const root = `/api/v1/workspaces/${workspace}`;
  const reminders = `${root}/businesses/${business}/reminder-tasks`;
  const withExpiry = reminders + '?include_expiry=true';
  const payments = `${root}/businesses/${business}/payment-reconciliation-reviews`;
  const historyPath = `${root}/conversations/${reminder.conversation}/messages`;
  const queue = page.getByRole('list', {name: 'Требует внимания', exact: true});
  const reminderRow = queue.getByTestId(`reminder-task-${reminder.id}`);
  const paymentRow = queue.locator(`[data-review-id="${payment.id}"]`);
  const history = page.getByRole('region', {name: 'История сообщений', exact: true});
  const work = page.getByRole('region', {name: 'Работа из поступления', exact: true});
  const booking = work.getByRole('region', {name: 'Запись сейчас', exact: true});
  const writes: string[] = [];
  page.on('request', request => {
    const path = new URL(request.url()).pathname;
    if (path.startsWith(root) && request.method() !== 'GET') writes.push(path);
  });

  async function pick(id = business) {
    const workspacePicker = page.getByLabel('Workspace', {exact: true});
    if (await workspacePicker.inputValue() !== workspace) await workspacePicker.selectOption(workspace);
    await page.getByRole('button', {name: new RegExp(id)}).click();
  }
  async function read(path: string) {
    const response = await page.request.get(path);
    expect(response.status()).toBe(200);
    return response.json();
  }
  const readPayment = () => Promise.all([
    read(payment.bookingPath), read(payment.obligationPath), read(payment.activityPath),
  ]);
  async function deadline() {
    const time = reminderRow.locator('time');
    await expect(reminderRow).toContainText('Актуально до');
    await expect(time).toHaveAttribute('datetime', reminder.expiresAt);
    const wall = new Date(reminder.expiresAt).toLocaleString('ru-RU', {
      timeZone: timezoneId, dateStyle: 'short', timeStyle: 'medium',
    });
    await expect(time).toHaveText(wall + ' GMT+7');
    const legacy = await read(reminders);
    expect(legacy.items).toHaveLength(1);
    expect(legacy.items[0].id).toBe(reminder.id);
    expect(legacy.items[0]).not.toHaveProperty('expires_at');
    expect(await read(withExpiry)).toEqual({items: [{...legacy.items[0], expires_at: reminder.expiresAt}]});
  }
  async function both() {
    await expect(queue.getByRole('listitem')).toHaveCount(2);
    await expect(reminderRow).toContainText(`Клиент №${reminder.client}`);
    await expect(reminderRow).toContainText(closed);
    await expect(paymentRow).toContainText(`Клиент №${payment.client}`);
    await expect(paymentRow).toContainText('Получено 500 ₽');
    await expect(paymentRow).toContainText(late);
  }
  async function openReminder() {
    await reminderRow.getByRole('link', {name: 'Открыть диалог', exact: true}).click();
    await expect(history).toHaveAttribute('id', `conversation-${reminder.conversation}`);
    await expect(history.getByText(closed, {exact: true})).toBeVisible();
    await expect(history.getByTestId(`message-${reminder.confirmation}`)).toBeVisible();
  }
  async function openPayment() {
    await paymentRow.getByRole('button', {name: 'Открыть работу', exact: true}).click();
    await expect(work).toContainText(`Клиент №${payment.client}`);
    await expect(work.getByTestId('service-request-id')).toHaveText(payment.request);
    await expect(booking).toHaveAttribute('data-session-id', payment.session);
    await expect(booking.getByRole('region', {name: 'Исходное удержание'}))
      .toHaveAttribute('data-hold-id', payment.hold);
    await expect(booking).toContainText(`Визит по этому удержанию не подтверждён. ${late}`);
    await expect(booking.getByTestId('payment-obligation')).toContainText('Получено 500 ₽');
    await expect(booking.getByText('Срок исходного удержания').locator('time')).toHaveAttribute('datetime', payment.deadline);
  }
  const backFromReminder = () => history.getByRole('button', {name: 'Вернуться к задачам'}).click();
  const closeWork = () => work.getByRole('button', {name: 'Закрыть работу'}).click();
  const refreshReminders = () => queue.getByRole('button', {name: 'Обновить напоминания'}).click();
  const refreshPayments = () => queue.getByRole('button', {name: 'Обновить поступления'}).click();
  async function cleared(hideConversation: boolean) {
    await expect(reminderRow).toHaveCount(0);
    await expect(paymentRow).toHaveCount(0);
    await expect(work).toHaveCount(0);
    if (hideConversation) {
      await expect(page.locator(`[id="conversation-${reminder.conversation}"]`)).toHaveCount(0);
    }
    await expect(history.getByText(closed, {exact: true})).toHaveCount(0);
  }

  await page.goto('/');
  await page.getByLabel('Логин').fill(login);
  await page.getByLabel('Пароль').fill(readFileSync(passwordFile!, 'utf8'));
  await page.getByRole('button', {name: 'Войти', exact: true}).click();
  await pick();
  const original = await readPayment();
  expect(Date.parse(reminder.expiresAt)).toBeLessThan(Date.parse(reminder.visitStart));
  await both();
  await deadline();
  await openReminder();
  await backFromReminder();
  await expect(page.getByRole('heading', {name: 'Требует внимания'})).toBeFocused();
  await openPayment();
  await closeWork();

  await page.reload();
  await pick();
  await both();
  await deadline();
  await Promise.all([refreshReminders(), refreshPayments()]);
  await both();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);

  for (const [path, refresh, other, back, error] of [
    [reminders, refreshReminders, openPayment, closeWork, 'Не удалось прочитать задачи по напоминаниям.'],
    [payments, refreshPayments, openReminder, backFromReminder, 'Не удалось загрузить поступления.'],
  ] as const) {
    await page.route(url => url.pathname === path, route => route.fulfill({
      status: 503, json: {error: {code: 'DEPENDENCY_UNAVAILABLE'}},
    }), {times: 1});
    await refresh();
    await expect(queue.getByRole('alert')).toHaveText(error);
    await expect(queue.getByRole('listitem')).toHaveCount(1);
    await other();
    await back();
    await refresh();
    await both();
  }

  for (const [open, path, refresh] of [
    [openReminder, historyPath, () => history.getByRole('button', {name: 'Обновить сообщения'}).click()],
    [openPayment, payment.bookingPath.split('?')[0], async () => {}],
  ] as const) {
    for (const revoke of [false, true]) {
      await open();
      const releaseDetail = await delayRead(page, path, refresh);
      const releaseQueue = await delayRead(page, reminders, refreshReminders);
      if (revoke) await changeFixture(fixture, 'revoke');
      try {
        if (revoke) {
          const checked = page.waitForResponse(response => new URL(response.url()).pathname === '/api/v1/auth/session');
          await page.evaluate(() => window.dispatchEvent(new Event('focus')));
          expect((await (await checked).json()).memberships).toHaveLength(0);
          await expect(page.locator('#owner-attention')).toHaveCount(0);
          expect((await page.request.get(withExpiry)).status()).toBe(403);
        } else {
          await pick(otherBusiness);
          await expect(queue.getByText('Задач по напоминаниям нет.')).toBeVisible();
          await expect(queue.getByText('Поступлений на разбор нет.')).toBeVisible();
        }
        await cleared(revoke || open === openReminder);
      } finally {
        await Promise.all([releaseDetail(), releaseQueue()]);
        if (revoke) await changeFixture(fixture, 'restore');
      }
      await cleared(revoke || open === openReminder);
      if (revoke) await page.reload();
      await pick();
      await both();
    }
  }

  await changeFixture(fixture, 'expire');
  try {
    await refreshReminders();
    await expect(queue.getByText('Задач по напоминаниям нет.')).toBeVisible();
    await expect(reminderRow).toHaveCount(0);
    expect(await read(withExpiry)).toEqual({items: []});
    expect(await read(reminders)).toEqual({items: []});
    await openPayment();
    await closeWork();
  } finally {
    await changeFixture(fixture, 'restore-clock');
  }

  expect(await readPayment()).toEqual(original);
  expect(writes).toEqual([]);
  expect(page.viewportSize()).toEqual(info.project.name === 'chromium-narrow'
    ? {width: 393, height: 727} : {width: 1280, height: 720});
  const evidence = JSON.stringify({viewport: page.viewportSize(), reminder: reminder.id, payment: payment.id,
    expiresAt: reminder.expiresAt, visitStart: reminder.visitStart, hiddenAtExpiry: true,
    hold: payment.hold, session: payment.session, receivedMinor: 50_000, browserWriteCount: writes.length,
    businessSwitches: 2, accessRevocations: 2, independentFailures: 2, delayedResponses: 8}, null, 2);
  const filename = `m10-owner-attention-${info.project.name}.json`;
  if (process.env.ASM_BROWSER_REPORT_DIR) {
    writeFileSync(resolve(process.env.ASM_BROWSER_REPORT_DIR, filename), evidence + '\n');
  }
  await info.attach(filename, {body: evidence, contentType: 'application/json'});
});
