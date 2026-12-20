import {readFileSync} from 'node:fs';
import {chromium, devices, expect} from '@playwright/test';

const input = JSON.parse(readFileSync(0, 'utf8'));
const check = expect.configure({timeout: 10_000});
const browser = await chromium.launch();

try {
  for (const options of [
    {viewport: {width: 1280, height: 720}},
    {...devices['Pixel 5'], viewport: {width: 393, height: 727}},
  ]) {
    const context = await browser.newContext({...options, locale: 'ru-RU', timezoneId: 'Asia/Novosibirsk'});
    try {
      const page = await context.newPage();
      await page.goto(input.origin);
      await page.getByLabel('Логин', {exact: true}).fill(input.login);
      await page.getByLabel('Пароль', {exact: true}).fill(input.password);
      await page.getByRole('button', {name: 'Войти', exact: true}).click();
      for (const phase of ['initial', 'reload']) {
        if (phase === 'reload') await page.reload();
        await check(page.getByText('ACTIVE SESSION', {exact: true})).toBeVisible();
        expect(page.viewportSize()).toEqual(options.viewport);
        const workspace = page.getByLabel('Workspace', {exact: true});
        if (await workspace.inputValue() !== input.workspace) await workspace.selectOption(input.workspace);
        await page.getByRole('button', {name: new RegExp(input.business)}).click();

        const queue = page.getByRole('region', {name: 'Запросы владельцу', exact: true});
        const task = queue.getByTestId(`escalation-${input.task}`);
        await check(task).toBeVisible();
        await check(queue.getByTestId(/^escalation-[0-9a-f]{8}-/)).toHaveCount(1);
        await task.click();
        const detail = queue.getByRole('region', {name: 'Карточка запроса', exact: true});
        await check(detail.getByText(input.question, {exact: true})).toBeVisible();
        const fact = detail.getByText(new RegExp(`розой.*${input.message}`));
        await check(fact).toBeVisible();
        await detail.getByText('Связанный диалог и клиент', {exact: true}).click();
        for (const id of [input.task, input.conversation, input.client]) {
          await check(detail.getByText(id, {exact: true})).toBeVisible();
        }
        const internalReply = detail.getByRole('button', {name: 'Сохранить внутренний ответ', exact: true});
        await check(internalReply).toBeEnabled();

        const other = page.getByTestId(`conversation-${input.second}`);
        const target = page.getByTestId(`conversation-${input.conversation}`);
        const draft = page.getByLabel('Ручной текстовый ответ', {exact: true});
        await other.click();
        await check(other).toHaveAttribute('aria-pressed', 'true');
        await check(page.getByText('Мой вопрос из второй переписки', {exact: true})).toBeVisible();
        await check(draft).toBeEditable();
        const privateText = 'Только для второго клиента ' + phase;
        await draft.fill(privateText);

        await check(detail.getByText('Перекрытие старой татуировки', {exact: true})).toBeVisible();
        await detail.getByRole('button', {name: 'Открыть исходное сообщение', exact: true}).click();
        const history = page.getByRole('region', {name: 'История сообщений', exact: true});
        const row = history.locator(`[id="message-${input.message}"]`);
        await check(row).toBeFocused();
        await check(history).toHaveAttribute('id', 'conversation-' + input.conversation);
        await check(target).toHaveAttribute('aria-pressed', 'true');
        await check(row.getByText(input.caption, {exact: true})).toBeVisible();
        await check(draft).toHaveValue('');

        const path = `/workspaces/${input.workspace}/conversations/${input.conversation}/messages/${input.message}/files/${input.file}/read-grant`;
        const [grant] = await Promise.all([
          page.waitForResponse(r => r.request().method() === 'POST' && r.url().endsWith(path), {timeout: 10000}),
          row.getByRole('button', {name: 'Открыть изображение', exact: true}).click(),
        ]);
        expect(grant.status()).toBe(200);
        const pic = row.getByRole('img', {name: 'Изображение из диалога', exact: true});
        await check(pic).toBeVisible();
        const dimensions = await pic.evaluate(async e => {
          await e.decode();
          return [e.naturalWidth, e.naturalHeight];
        });
        expect(dimensions).toEqual([64, 96]);
        await row.getByRole('button', {name: 'Вернуться к запросу', exact: true}).click();
        await check(detail).toBeFocused();
        await check(pic).toHaveCount(0);
        await check(internalReply).toBeEnabled();
        await other.click();
        await check(draft).toHaveValue(privateText);
        await check(other).toHaveAttribute('aria-pressed', 'true');
        console.log(JSON.stringify({
          ...page.viewportSize(), phase, task: input.task, conversation: input.conversation,
          client: input.client, message: input.message, file: input.file, from: input.second,
          dimensions, grant_status: grant.status(), returned: true, draft_preserved: true,
        }));
      }
    } finally {
      await context.close();
    }
  }
} finally {
  await browser.close();
}
