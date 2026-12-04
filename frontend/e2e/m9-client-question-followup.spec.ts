import {readFileSync, writeFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {expect, test} from '@playwright/test';
import type {ReminderTask} from '../src/messaging-api';

const fixturePath = process.env.ASM_BROWSER_M9_FIXTURE_FILE;
const passwordPath = process.env.ASM_BROWSER_PASSWORD_FILE;
const routeMessages: Record<ReminderTask['route_detail'], string> = {
  REPLY_WINDOW_EXPIRED: 'Окно ответа в Telegram закрыто. Дождитесь нового сообщения клиента.',
  REPLY_RIGHTS_MISSING: 'У бизнес-подключения Telegram нет права ответа. Проверьте разрешение на ответы в настройках подключения.',
  SEND_REFUSED: 'Telegram отклонил отправку. Причина отказа неизвестна.',
  UNAVAILABLE: 'Отправка недоступна. Проверьте бизнес-подключение Telegram.',
};

test('M9.2A @narrow — причины и диалоги сохраняются после перезагрузки', async ({page}, info) => {
  test.skip(!fixturePath || !passwordPath, 'Requires the PostgreSQL M9.2A reminder tasks fixture');
  const fixture = JSON.parse(readFileSync(fixturePath!, 'utf8')) as {
    workspace: string; business: string; login: string; tasks: ReminderTask[]; scenario?: string;
  };
  const path = '/api/v1/workspaces/' + fixture.workspace + '/businesses/' + fixture.business + '/reminder-tasks';
  const panel = page.getByRole('region', {name: 'Напоминания в Action Center'});
  const history = page.getByRole('region', {name: 'История сообщений'});
  const checks: {phase: string; id: string; address: string; conversation: string; explanation: string}[] = [];

  async function check(phase: string) {
    const workspace = page.getByLabel('Workspace', {exact: true});
    if (await workspace.inputValue() !== fixture.workspace) await workspace.selectOption(fixture.workspace);
    const response = page.waitForResponse(item => new URL(item.url()).pathname === path);
    await page.getByRole('button', {name: new RegExp(fixture.business)}).click();
    const loaded = await response;
    expect(loaded.status()).toBe(200);
    expect((await loaded.json()).items).toEqual(fixture.tasks);
    await expect(panel.getByRole('listitem')).toHaveCount(fixture.tasks.length);
    for (const task of fixture.tasks) {
      const row = panel.getByTestId('reminder-task-' + task.id);
      const explanation = routeMessages[task.route_detail];
      await expect(row.getByText(explanation, {exact: true})).toBeVisible();
      const link = row.getByRole('link', {name: 'Открыть диалог'});
      const address = '#conversation-' + task.conversation_id;
      await expect(link).toHaveAttribute('href', address);
      await link.click();
      await expect(history).toHaveAttribute('id', address.slice(1));
      await expect(history.getByText(task.kind === 'DATE_QUESTION'
        ? /^На какую дату посмотреть варианты\?$/
        : /^Визит подтверждён\./)).toBeVisible();
      expect(new URL(page.url()).hash).toBe(address);
      checks.push({phase, id: task.id, address, conversation: task.conversation_id, explanation});
    }
  }

  await page.goto('/');
  await page.getByLabel('Логин').fill(fixture.login);
  await page.getByLabel('Пароль').fill(readFileSync(passwordPath!, 'utf8'));
  await page.getByRole('button', {name: 'Войти', exact: true}).click();
  await check('initial');
  await page.reload();
  await check('reload');

  const result = JSON.stringify({project: info.project.name, scenario: fixture.scenario, viewport: page.viewportSize(), checks}, null, 2);
  const dir = process.env.ASM_BROWSER_REPORT_DIR;
  const name = 'm9-2a-' + (fixture.scenario ? fixture.scenario + '-' : '') + info.project.name + '.json';
  if (dir) writeFileSync(resolve(dir, name), result + '\n');
  await info.attach(name, {body: result, contentType: 'application/json'});
});
