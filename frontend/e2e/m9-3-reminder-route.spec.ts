import {readFileSync, writeFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {expect, test} from '@playwright/test';
import type {ReminderTaskItem} from '../src/messaging-api';

const fixtureFile = process.env.ASM_BROWSER_M9_REMINDER_ROUTE_FIXTURE;
const passwordFile = process.env.ASM_BROWSER_PASSWORD_FILE;
const explanations = {
  closed: 'Окно ответа в Telegram закрыто. Дождитесь нового сообщения клиента.',
  revoked: 'У бизнес-подключения Telegram нет права ответа. Проверьте разрешение на ответы в настройках подключения.',
  legacy: 'Для этого диалога нет доступного маршрута отправки в Telegram.',
};

test('M9.3-R1 @narrow — причина и исходный диалог напоминания', async ({page}, info) => {
  test.skip(!fixtureFile || !passwordFile, 'Requires the PostgreSQL M9.3-R1 route fixture');
  const {workspace, business, login, task, cause, confirmation, confirmationText} =
    JSON.parse(readFileSync(fixtureFile!, 'utf8')) as {
      workspace: string;
      business: string;
      login: string;
      task: ReminderTaskItem;
      cause: keyof typeof explanations;
      confirmation: string;
      confirmationText: string;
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
    const picker = page.getByLabel('Workspace', {exact: true});
    if (await picker.inputValue() !== workspace) await picker.selectOption(workspace);
    await page.getByRole('button', {name: new RegExp(business)}).click();
    await expect(panel.getByRole('listitem')).toHaveCount(1);
    const response = await page.request.get(new URL(path, page.url()).href);
    expect(response.status()).toBe(200);
    expect((await response.json()).items).toEqual([task]);
    const row = panel.getByTestId(`reminder-task-${task.id}`);
    await expect(row.getByText('Напоминание о визите', {exact: true})).toBeVisible();
    await expect(row.getByText(explanations[cause], {exact: true})).toBeVisible();
    await expect(row.getByRole('button')).toHaveCount(0);
    const link = row.getByRole('link', {name: 'Открыть диалог'});
    await expect(link).toHaveAttribute('href', address);
    await link.click();
    await expect(history).toHaveAttribute('id', address.slice(1));
    expect(new URL(page.url()).hash).toBe(address);
    await expect(history.getByTestId(`message-${confirmation}`).getByText(confirmationText, {exact: true})).toBeVisible();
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
  expect(page.viewportSize()).toEqual(info.project.name === 'chromium-narrow'
    ? {width: 393, height: 727}
    : {width: 1280, height: 720});

  const evidence = JSON.stringify({
    cause, project: info.project.name, viewport: page.viewportSize(), task,
    consoleWrites: writes.length, checks: [initial, reloaded],
  }, null, 2);
  const name = `m9-3-r1-${cause}-${info.project.name}.json`;
  if (process.env.ASM_BROWSER_REPORT_DIR) {
    writeFileSync(resolve(process.env.ASM_BROWSER_REPORT_DIR, name), evidence + '\n');
  }
  await info.attach(name, {body: evidence, contentType: 'application/json'});
});
