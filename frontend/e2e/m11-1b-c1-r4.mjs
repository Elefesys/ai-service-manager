import {readFileSync} from 'node:fs';
import {chromium, devices, expect} from '@playwright/test';

const input = JSON.parse(readFileSync(0, 'utf8'));
const check = expect.configure({timeout: 10_000});
const browser = await chromium.launch();
const sourceAction = /(открыть|перейти|посмотреть|показать).*(сообщен|фото|изображен|обращен|источник|диалог)/iu;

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

        const buttons = await detail.getByRole('button').allTextContents();
        const links = await detail.getByRole('link').allTextContents();
        const text = await detail.innerText();
        console.log(JSON.stringify({
          ...page.viewportSize(), phase, task: input.task, conversation: input.conversation,
          client: input.client, message: input.message,
          question: await detail.getByText(input.question, {exact: true}).innerText(),
          fact: await fact.innerText(), internal_reply_enabled: await internalReply.isEnabled(),
          cover_up_visible: /перекрыт/iu.test(text), original_text_visible: text.includes(input.caption),
          visible_images: await detail.locator('img:visible').count(),
          source_action: [...buttons, ...links].some(label => sourceAction.test(label)),
          actions: buttons, links,
        }));
      }
    } finally {
      await context.close();
    }
  }
} finally {
  await browser.close();
}
