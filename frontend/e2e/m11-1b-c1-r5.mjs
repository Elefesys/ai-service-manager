import {createInterface} from 'node:readline';
import {chromium, devices, expect} from '@playwright/test';

const pipe = createInterface({input: process.stdin, crlfDelay: Infinity});
const commands = pipe[Symbol.asyncIterator]();
const input = JSON.parse((await commands.next()).value);
const check = expect.configure({timeout: 10_000});
const api = `/api/v1/workspaces/${input.workspace}`;
const historyPath = `${api}/conversations/${input.conversation}/messages`;
const browser = await chromium.launch();

async function checkpoint(stage, fields = {}) {
  console.log(JSON.stringify({checkpoint: stage, ...fields}));
  const next = await commands.next();
  if (next.done) throw new Error(`Missing acknowledgement for ${stage}`);
  return JSON.parse(next.value);
}

async function chooseBusiness(page) {
  await check(page.getByText('ACTIVE SESSION', {exact: true})).toBeVisible();
  const workspace = page.getByLabel('Workspace', {exact: true});
  if (await workspace.inputValue() !== input.workspace) await workspace.selectOption(input.workspace);
  await page.getByRole('button', {name: new RegExp(input.business)}).click();
}

async function post(page, path, button, stage, status) {
  const [response] = await Promise.all([
    page.waitForResponse(item => item.request().method() === 'POST' && new URL(item.url()).pathname === path),
    button.click(),
  ]);
  const value = await response.json();
  if (response.status() !== status) {
    console.log(JSON.stringify({phase: 'rejected', operation: stage, status: response.status(), error: value.error}));
  }
  expect(response.status(), stage).toBe(status);
  return value;
}

function chat(page, id) {
  return page.getByTestId(`conversation-${id}`);
}

function history(page) {
  return page.getByRole('region', {name: 'История сообщений', exact: true});
}

function draft(page) {
  return page.getByLabel('Ручной текстовый ответ', {exact: true});
}

async function selectChat(page, conversation, client) {
  const item = chat(page, conversation);
  await check(item).toContainText(`Клиент №${client}`);
  await item.click();
  await check(item).toHaveAttribute('aria-pressed', 'true');
  await check(history(page)).toHaveAttribute('id', `conversation-${conversation}`);
}

async function checkPhoto(page, phase, privateText) {
  const queue = page.getByRole('region', {name: 'Запросы владельцу', exact: true});
  const task = queue.getByTestId(`escalation-${input.task}`);
  await check(task).toBeVisible();
  await check(queue.getByTestId(/^escalation-[0-9a-f]{8}-/)).toHaveCount(1);
  await task.click();
  const detail = queue.getByRole('region', {name: 'Карточка запроса', exact: true});
  await check(detail.getByText(input.question, {exact: true})).toBeVisible();
  await check(detail.getByText(new RegExp(`розой.*${input.message}`))).toBeVisible();
  await detail.getByText('Связанный диалог и клиент', {exact: true}).click();
  for (const id of [input.task, input.conversation, input.client]) {
    await check(detail.getByText(id, {exact: true})).toBeVisible();
  }
  const internalReply = detail.getByRole('button', {name: 'Сохранить внутренний ответ', exact: true});
  await check(internalReply).toBeEnabled();

  await selectChat(page, input.second, input.second_client);
  await check(page.getByText('Мой вопрос из второй переписки', {exact: true})).toBeVisible();
  await check(draft(page)).toBeEditable();
  await draft(page).fill(privateText);
  await check(detail.getByText('Перекрытие старой татуировки', {exact: true})).toBeVisible();
  await detail.getByRole('button', {name: 'Открыть исходное сообщение', exact: true}).click();
  const row = history(page).getByTestId(`message-${input.message}`);
  await check(row).toBeFocused();
  await check(history(page)).toHaveAttribute('id', `conversation-${input.conversation}`);
  await check(chat(page, input.conversation)).toHaveAttribute('aria-pressed', 'true');
  await check(row.getByText(input.caption, {exact: true})).toBeVisible();
  await check(draft(page)).toHaveValue('');

  const grantPath = `${historyPath}/${input.message}/files/${input.file}/read-grant`;
  const [grant] = await Promise.all([
    page.waitForResponse(r => r.request().method() === 'POST' && new URL(r.url()).pathname === grantPath),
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
  await selectChat(page, input.second, input.second_client);
  await check(draft(page)).toHaveValue(privateText);
  console.log(JSON.stringify({
    ...page.viewportSize(), phase, task: input.task, conversation: input.conversation,
    client: input.client, message: input.message, file: input.file, from: input.second,
    dimensions, grant_status: grant.status(), returned: true, draft_preserved: true,
  }));
}

async function checkDelivered(page, message, phase) {
  await selectChat(page, input.conversation, input.client);
  const panel = history(page);
  await panel.getByRole('button', {name: 'Обновить сообщения', exact: true}).click();
  const row = panel.getByTestId(`message-${message}`);
  await check(row.getByText(input.reply, {exact: true})).toBeVisible();
  await check(row.getByText('Канал принял', {exact: true})).toBeVisible();
  await check(panel.getByText(input.reply, {exact: true})).toHaveCount(1);
  await check(panel.getByText('Исходящее', {exact: true})).toHaveCount(1);
  await check(panel.getByText(input.note, {exact: true})).toHaveCount(0);
  await check(draft(page)).toHaveValue('');
  await selectChat(page, input.second, input.second_client);
  await check(history(page).getByText('Мой вопрос из второй переписки', {exact: true})).toBeVisible();
  await check(history(page).getByText('Исходящее', {exact: true})).toHaveCount(0);
  console.log(JSON.stringify({
    ...page.viewportSize(), phase, conversation: input.conversation,
    client: input.client, message, text: input.reply, delivery: 'Канал принял', other_outbound: 0,
  }));
}

try {
  const views = [];
  for (const options of [
    {viewport: {width: 1280, height: 720}},
    {...devices['Pixel 5'], viewport: {width: 393, height: 727}},
  ]) {
    const context = await browser.newContext({...options, locale: 'ru-RU', timezoneId: 'Asia/Novosibirsk'});
    const page = await context.newPage();
    await page.goto(input.origin);
    await page.getByLabel('Логин', {exact: true}).fill(input.login);
    await page.getByLabel('Пароль', {exact: true}).fill(input.password);
    await page.getByRole('button', {name: 'Войти', exact: true}).click();
    const finalDraft = `Черновик только для второго клиента ${options.viewport.width} reload`;
    for (const phase of ['initial', 'reload']) {
      if (phase === 'reload') await page.reload();
      await chooseBusiness(page);
      expect(page.viewportSize()).toEqual(options.viewport);
      const privateText = phase === 'reload' ? finalDraft : `Черновик только для второго клиента ${options.viewport.width} initial`;
      await checkPhoto(page, phase, privateText);
    }
    views.push({page, finalDraft});
  }
  await checkpoint('before_reply');

  const {page} = views[0];
  const detail = page.getByRole('region', {name: 'Карточка запроса', exact: true});
  await detail.getByRole('button', {name: 'Открыть исходное сообщение', exact: true}).click();
  await check(history(page).getByTestId(`message-${input.message}`)).toBeFocused();
  await check(chat(page, input.conversation)).toContainText(`Клиент №${input.client}`);
  await check(chat(page, input.conversation)).toHaveAttribute('aria-pressed', 'true');
  await check(draft(page)).toHaveValue('');

  await detail.getByLabel('Внутренний ответ владельца', {exact: true}).fill(input.note);
  const internal = await post(page, `${api}/escalations/${input.task}/resolve`,
    detail.getByRole('button', {name: 'Сохранить внутренний ответ', exact: true}), 'internal', 200);
  await check(detail.getByText('Сохранённый внутренний ответ', {exact: true})).toBeVisible();
  await check(detail.getByText(input.note, {exact: true})).toBeVisible();
  await checkpoint('internal', {receipt: internal.result.receipt_id, status: internal.result.accepted_status});

  await selectChat(page, input.conversation, input.client);
  const control = history(page).getByRole('region', {name: 'Управление диалогом', exact: true});
  const refreshed = page.waitForResponse(item => item.request().method() === 'GET' &&
    new URL(item.url()).pathname === `${api}/conversations/${input.conversation}/control`);
  await control.getByRole('button', {name: 'Обновить режим', exact: true}).click();
  expect((await refreshed).status()).toBe(200);
  const takeover = await post(page, `${api}/conversations/${input.conversation}/takeover`,
    control.getByRole('button', {name: 'Забрать управление', exact: true}), 'takeover', 200);
  await check(control.getByText('Управление у мастера', {exact: true})).toBeVisible();
  await checkpoint('takeover', {receipt: takeover.result.receipt_id, mode: takeover.result.accepted_mode});

  await check(history(page)).toHaveAttribute('id', `conversation-${input.conversation}`);
  await check(chat(page, input.conversation)).toHaveAttribute('aria-pressed', 'true');
  await check(draft(page)).toHaveValue('');
  await draft(page).fill(input.reply);
  const receipt = await post(page, historyPath,
    history(page).getByRole('button', {name: 'Проверить и отправить', exact: true}), 'enqueue', 202);
  expect(receipt.outcome).toBe('ACCEPTED');
  await check(history(page).getByTestId(`message-${receipt.message_id}`).getByText('В очереди', {exact: true})).toBeVisible();
  await checkpoint('enqueued', {receipt: receipt.receipt_id, message: receipt.message_id});

  for (const view of views) {
    await checkDelivered(view.page, receipt.message_id, 'delivered');
    await check(draft(view.page)).toHaveValue(view.finalDraft);
    console.log(JSON.stringify({...view.page.viewportSize(), phase: 'after_send', draft_preserved: true,
      conversation: input.second, client: input.second_client}));
    await view.page.reload();
    await chooseBusiness(view.page);
    await checkDelivered(view.page, receipt.message_id, 'after_delivery_reload');
  }
  await checkpoint('replay');
  for (const view of views) await checkDelivered(view.page, receipt.message_id, 'after_replay');
} finally {
  await browser.close();
  pipe.close();
  process.stdin.pause();
}
