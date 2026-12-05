import {readFileSync, writeFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {expect, test} from '@playwright/test';
import type {PaymentHoldWarningTask} from '../src/messaging-api';

const fixtureFile = process.env.ASM_BROWSER_M9_HOLD_WARNING_FIXTURE;
const passwordFile = process.env.ASM_BROWSER_PASSWORD_FILE;
const explanation = 'Окно ответа в Telegram закрыто. Дождитесь нового сообщения клиента.';

test('M9.2C @narrow — предупреждение о предоплате открывает исходный диалог', async ({page}, info) => {
  test.skip(!fixtureFile || !passwordFile, 'Requires the PostgreSQL M9.2C warning fixture');
  const {workspace, business, login, task, linkMessage} = JSON.parse(readFileSync(fixtureFile!, 'utf8')) as {
    workspace: string;
    business: string;
    login: string;
    task: PaymentHoldWarningTask;
    linkMessage: string;
  };
  const path = `/api/v1/workspaces/${workspace}/businesses/${business}/reminder-tasks`;
  const panel = page.getByRole('region', {name: 'Напоминания в Action Center'});
  const history = page.getByRole('region', {name: 'История сообщений'});
  const address = `#conversation-${task.conversation_id}`;
  const writes: string[] = [];
  page.on('request', request => {
    const path = new URL(request.url()).pathname;
    if (request.method() === 'POST' && path.includes('/conversations/')) writes.push(path);
  });

  async function check(phase: string) {
    const choice = page.getByLabel('Workspace', {exact: true});
    if (await choice.inputValue() !== workspace) await choice.selectOption(workspace);
    await page.getByRole('button', {name: new RegExp(business)}).click();
    await expect(panel.getByRole('listitem')).toHaveCount(1);
    const response = await page.request.get(new URL(path, page.url()).href);
    expect(response.status()).toBe(200);
    expect((await response.json()).items).toEqual([task]);
    const row = panel.getByTestId(`reminder-task-${task.id}`);
    await expect(row.getByText('Предупреждение о предоплате', {exact: true})).toBeVisible();
    await expect(row.getByText(explanation, {exact: true})).toBeVisible();
    await expect(row.getByRole('button')).toHaveCount(0);
    const link = row.getByRole('link', {name: 'Открыть диалог'});
    await expect(link).toHaveAttribute('href', address);
    await link.click();
    await expect(history).toHaveAttribute('id', address.slice(1));
    expect(new URL(page.url()).hash).toBe(address);
    await expect(history.getByTestId(`message-${linkMessage}`).getByText(/^Предоплата 500 ₽\./)).toBeVisible();
    return {phase, id: task.id, address, text: await row.innerText()};
  }

  await page.goto('/');
  await page.getByLabel('Логин').fill(login);
  await page.getByLabel('Пароль').fill(readFileSync(passwordFile!, 'utf8'));
  await page.getByRole('button', {name: 'Войти', exact: true}).click();
  const initial = await check('initial');
  await page.reload();
  const reloaded = await check('reload');
  expect(writes).toEqual([]);

  const result = JSON.stringify({
    project: info.project.name, viewport: page.viewportSize(), hold: task.hold_id,
    sourceOutbox: task.source_outbox_id, consoleWrites: writes.length, checks: [initial, reloaded],
  }, null, 2);
  const name = `m9-2c-${info.project.name}.json`;
  const dir = process.env.ASM_BROWSER_REPORT_DIR;
  if (dir) writeFileSync(resolve(dir, name), result + '\n');
  await info.attach(name, {body: result, contentType: 'application/json'});
});
