import {readFileSync, writeFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {expect, test} from '@playwright/test';
import type {ReminderTask} from '../src/messaging-api';

const fixturePath = process.env.ASM_BROWSER_M9_FIXTURE_FILE;
const passwordPath = process.env.ASM_BROWSER_PASSWORD_FILE;
const closed = 'Окно ответа в Telegram закрыто. Дождитесь нового сообщения клиента.';

test('M9.2A @narrow — задачи остаются на тех же диалогах после перезагрузки', async ({page}, info) => {
  test.skip(!fixturePath || !passwordPath, 'Requires the two closed routes from the PostgreSQL M9.2A fixture');
  const fixture = JSON.parse(readFileSync(fixturePath!, 'utf8')) as {
    workspace: string; business: string; login: string; tasks: ReminderTask[];
  };
  const path = '/api/v1/workspaces/' + fixture.workspace + '/businesses/' + fixture.business + '/reminder-tasks';
  const panel = page.getByRole('region', {name: 'Напоминания в Action Center'});
  const history = page.getByRole('region', {name: 'История сообщений'});
  const checks: {phase: string; id: string; address: string; conversation: string}[] = [];

  async function check(phase: string) {
    const workspace = page.getByLabel('Workspace', {exact: true});
    if (await workspace.inputValue() !== fixture.workspace) await workspace.selectOption(fixture.workspace);
    const response = page.waitForResponse(item => new URL(item.url()).pathname === path);
    await page.getByRole('button', {name: new RegExp(fixture.business)}).click();
    const loaded = await response;
    expect(loaded.status()).toBe(200);
    expect((await loaded.json()).items).toEqual(fixture.tasks);
    await expect(panel.getByText(closed, {exact: true})).toHaveCount(2);
    for (const task of fixture.tasks) {
      const row = panel.getByTestId('reminder-task-' + task.id);
      const link = row.getByRole('link', {name: 'Открыть диалог'});
      const address = '#conversation-' + task.conversation_id;
      await expect(link).toHaveAttribute('href', address);
      await link.click();
      await expect(history).toHaveAttribute('id', address.slice(1));
      await expect(history.getByText(task.kind === 'DATE_QUESTION'
        ? 'На какую дату посмотреть варианты?'
        : /^Визит подтверждён\./)).toBeVisible();
      expect(new URL(page.url()).hash).toBe(address);
      checks.push({phase, id: task.id, address, conversation: task.conversation_id});
    }
  }

  await page.goto('/');
  await page.getByLabel('Логин').fill(fixture.login);
  await page.getByLabel('Пароль').fill(readFileSync(passwordPath!, 'utf8'));
  await page.getByRole('button', {name: 'Войти', exact: true}).click();
  await check('initial');
  await page.reload();
  await check('reload');

  const result = JSON.stringify({project: info.project.name, viewport: page.viewportSize(), checks}, null, 2);
  const dir = process.env.ASM_BROWSER_REPORT_DIR;
  const name = 'm9-2a-' + info.project.name + '.json';
  if (dir) writeFileSync(resolve(dir, name), result + '\n');
  await info.attach(name, {body: result, contentType: 'application/json'});
});
