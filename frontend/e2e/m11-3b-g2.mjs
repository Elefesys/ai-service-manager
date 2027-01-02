import {randomUUID} from 'node:crypto';
import {createInterface} from 'node:readline';
import {chromium, expect} from '@playwright/test';

const stdin = createInterface({input: process.stdin, crlfDelay: Infinity});
const lines = stdin[Symbol.asyncIterator]();
const receive = async () => JSON.parse((await lines.next()).value);
const emit = row => console.log(JSON.stringify(row));
const check = expect.configure({timeout: 8_000});
const viewports = [{width: 1280, height: 720}, {width: 393, height: 727}];
const input = await receive();
const opsApi = `/api/v1/ops/workspaces/${input.workspace}`;
const browser = await chromium.launch();

async function openPage(path, credentials, loginLabel) {
  const context = await browser.newContext({baseURL: input.origin, viewport: viewports[0],
    locale: 'ru-RU', timezoneId: 'Asia/Novosibirsk'});
  await context.route('**/*', route => new URL(route.request().url()).origin === input.origin
    ? route.continue() : route.abort());
  const page = await context.newPage();
  page.setDefaultTimeout(8_000);
  await page.goto(path);
  await page.getByLabel('Логин', {exact: true}).fill(credentials.login);
  await page.getByLabel('Пароль', {exact: true}).fill(credentials.password);
  await page.getByRole('button', {name: loginLabel, exact: true}).click();
  return page;
}

const button = (where, name) => where.getByRole('button', {name, exact: true});
const region = (page, name) => page.getByRole('region', {name, exact: true});

try {
  const owner = await openPage('/', input.owner, 'Войти');
  const ops = await openPage('/ops/', input.operator, 'Войти в Platform Ops');
  const history = region(owner, 'История сообщений');
  const control = region(owner, 'Управление диалогом');
  const conversations = owner.getByTestId(`conversation-${input.conversation}`);
  const incidents = region(ops, 'Инциденты и восстановление');
  const card = region(ops, 'Карточка инцидента');
  await check(button(ops, 'Выйти из Platform Ops')).toBeVisible();

  async function chooseOwner() {
    const workspace = owner.getByLabel('Workspace', {exact: true});
    await check(workspace).toBeVisible();
    if (await workspace.inputValue() !== input.workspace) await workspace.selectOption(input.workspace);
    await check(conversations).toBeVisible();
    if (await conversations.getAttribute('aria-pressed') !== 'true') await conversations.click();
  }

  async function chooseWorkspace(label) {
    const selected = region(ops, 'Рабочие пространства').getByText(label, {exact: true}).locator('..');
    await check(selected).toBeVisible();
    if (await selected.getAttribute('aria-pressed') !== 'true') await selected.click();
    await check(incidents).toBeVisible();
  }

  async function openIncident(kind, id) {
    const row = button(incidents, `${kind} #${id.slice(-12)}`);
    await check(row).toBeVisible();
    if (await row.getAttribute('aria-expanded') !== 'true') await row.click();
    await check(card.getByText(id, {exact: true})).toBeVisible();
  }

  async function observe(state, reload) {
    if (reload) await Promise.all([owner.reload(), ops.reload()]);
    await chooseOwner();
    if (!reload) {
      await button(history, 'Обновить сообщения').click();
      await button(control, 'Обновить режим').click();
    }
    await check(control.getByText('Управление у мастера', {exact: true})).toBeVisible();
    const sent = history.getByTestId(`message-${state.message}`);
    await check(sent.getByText('Исходящее', {exact: true})).toBeVisible();
    await check(sent.getByText(state.reply, {exact: true})).toBeVisible();
    await check(sent.getByText('Результат неизвестен — повтора нет · UNKNOWN_EXTERNAL_RESULT', {exact: true})).toBeVisible();
    await check(sent.getByRole('button')).toHaveCount(0);
    await check(button(history, 'Повторить исходный ответ')).toHaveCount(0);
    await check(history.locator('ol.message-list > li')).toHaveCount(state.message_count);
    emit({cabinet: 'OWNER', checkpoint: state.label, ...owner.viewportSize(), reload,
      conversation: input.conversation, message: state.message, status: 'UNKNOWN'});

    await chooseWorkspace(state.workspace_label);
    if (!reload) await button(incidents, 'Обновить инциденты').click();
    await openIncident('Задание', state.job);
    await check(card.getByText(state.outbox, {exact: true})).toBeVisible();
    await check(card.getByText(state.correlation, {exact: true})).toBeVisible();
    await check(card.getByText(state.run, {exact: true})).toBeVisible();
    for (const [label, value] of [['Вид задания', 'SEND_AI_TEXT'], ['Состояние отправки', 'UNKNOWN'],
      ['Причина', 'UNKNOWN_EXTERNAL_RESULT']]) {
      await check(card.getByText(label, {exact: true}).locator('..').getByText(value, {exact: true})).toBeVisible();
    }
    await check(card.getByText('Начало внешней отправки', {exact: true}).locator('..').locator('time'))
      .toHaveAttribute('datetime', state.started);
    await check(card.getByText('Команда недоступна', {exact: true})).toBeVisible();
    await check(button(card, 'Подтвердить Retry')).toHaveCount(0);
    const screen = await ops.locator('main').innerText();
    if ([state.reply, state.question, input.owner.password, input.operator.password].some(value => screen.includes(value))) {
      throw new Error('Private G2 data is visible in Platform Ops');
    }
    await check.poll(() => ops.evaluate(() => document.documentElement.scrollWidth))
      .toBeLessThanOrEqual(ops.viewportSize().width);
    emit({cabinet: 'OPS', checkpoint: state.label, ...ops.viewportSize(), reload,
      job: state.job, outbox: state.outbox, status: 'UNKNOWN', retry: false});
  }

  async function postRetry(state) {
    const path = `${opsApi}/recovery/retry/${state.job}`;
    const key = randomUUID();
    const command = {version: state.version, reason: 'Проверка неопределённой отправки G2'};
    const session = await ops.request.get('/api/v1/ops/auth/session');
    check(session.status()).toBe(200);
    const response = await ops.request.post(path, {data: command, headers: {
      Origin: input.origin, 'Idempotency-Key': key, 'X-CSRF-Token': (await session.json()).csrf_token,
    }});
    return {path, key, command, status: response.status(), body: await response.json()};
  }

  async function postReplay(state) {
    const path = `${opsApi}/recovery/replay/${state.inbox}`;
    await ops.setViewportSize(viewports[0]);
    await openIncident('Входящее событие', state.inbox);
    await card.getByLabel('Основание', {exact: true}).fill('Проверка исходного события G2');
    const [response] = await Promise.all([
      ops.waitForResponse(item => new URL(item.url()).pathname === path && item.request().method() === 'POST'),
      button(card, 'Подтвердить Replay').click(),
    ]);
    const body = await response.json();
    if (response.status() === 200 && body.status === 'COMPLETED') {
      const receipt = region(card, 'Результат команды');
      await check(receipt.getByText('Команда завершена', {exact: true})).toBeVisible();
      await check(receipt.getByText('ALREADY_APPLIED', {exact: true})).toBeVisible();
      await check(receipt.getByText(state.inbox, {exact: true})).toBeVisible();
    }
    return {path, status: response.status(), body, command: response.request().postDataJSON(),
      key: await response.request().headerValue('idempotency-key')};
  }

  emit({result: 'ready'});
  for (;;) {
    const state = await receive();
    if (state.phase === 'finish') {
      emit({result: 'finished'});
      break;
    }
    if (state.phase === 'observe') {
      for (const viewport of viewports) {
        await Promise.all([owner.setViewportSize(viewport), ops.setViewportSize(viewport)]);
        await observe(state, false);
        await observe(state, true);
      }
      emit({result: 'observed'});
    } else if (state.phase === 'retry') {
      emit({result: await postRetry(state)});
    } else if (state.phase === 'replay') {
      emit({result: await postReplay(state)});
    } else {
      throw new Error('Unexpected G2 browser checkpoint');
    }
  }
} finally {
  stdin.close();
  process.stdin.pause();
  await browser.close();
}
