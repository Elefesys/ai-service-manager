import {readFileSync} from 'node:fs';
import {chromium, devices, expect} from '@playwright/test';

const input = JSON.parse(readFileSync(0, 'utf8'));
const check = expect.configure({timeout: 10_000});
const browser = await chromium.launch();
try {
  for (const [profile, options] of [
    ['desktop', {viewport: {width: 1280, height: 720}}],
    ['narrow', {...devices['Pixel 5'], viewport: {width: 393, height: 727}}],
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
        await check(queue.getByText('Запросов с этим статусом нет.', {exact: true})).toBeVisible();
        await check(queue.getByTestId(/^escalation-[0-9a-f]{8}-/)).toHaveCount(0);
        await check(queue.getByRole('region', {name: 'Карточка запроса'})).toHaveCount(0);

        const dialogs = page.getByRole('region', {name: 'Диалоги', exact: true});
        const chat = dialogs.getByTestId(`conversation-${input.conversation}`);
        await check(chat).toContainText(`Клиент №${input.client}`);
        await chat.click();
        const history = page.getByRole('region', {name: 'История сообщений', exact: true});
        await check(history).toHaveAttribute('id', `conversation-${input.conversation}`);
        const source = history.getByTestId(`message-${input.message}`);
        await check(source).toContainText(input.caption);
        await check(source.getByRole('button', {name: 'Открыть изображение', exact: true})).toBeEnabled();
        await check(history.getByText('Исходящее', {exact: true})).toHaveCount(0);
        console.log(JSON.stringify({profile, phase, viewport: page.viewportSize(), pending: 0,
          client: input.client, conversation: input.conversation, message: input.message,
          original_photo_action: true, outbound: 0}));
      }
    } finally {
      await context.close();
    }
  }
} finally {
  await browser.close();
}
