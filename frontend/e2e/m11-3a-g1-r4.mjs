import {createInterface} from 'node:readline';
import {chromium, expect} from '@playwright/test';

const stdin = createInterface({input: process.stdin, crlfDelay: Infinity});
const lines = stdin[Symbol.asyncIterator]();
const read = async () => JSON.parse((await lines.next()).value);
const emit = row => console.log(JSON.stringify(row));
const desktop = {width: 1280, height: 720};
const narrow = {width: 393, height: 727};
const check = expect.configure({timeout: 8_000});
const input = await read();
const prefix = `/api/v1/workspaces/${input.workspace}/conversations/${input.conversation}`;
const browser = await chromium.launch();

try {
  const page = await browser.newPage({viewport: desktop, locale: 'ru-RU', timezoneId: 'Asia/Novosibirsk'});
  page.setDefaultTimeout(8_000);
  const control = page.getByRole('region', {name: 'Управление диалогом', exact: true});
  const native = page.getByRole('region', {name: 'Сверка контекста', exact: true});
  const facts = native.getByRole('region', {name: 'Сохранённый контекст', exact: true});
  const history = page.getByRole('region', {name: 'История сообщений', exact: true});
  const conversation = page.getByTestId(`conversation-${input.conversation}`);
  const button = (where, label) => where.getByRole('button', {name: label, exact: true});
  const states = {
    AI: 'Автоматика разрешена', HUMAN: 'Управление у мастера',
  };
  const deliveries = {
    PENDING: 'В очереди', SENT: 'Канал принял', FAILED: 'Отправка отклонена',
  };

  async function choose() {
    const workspace = page.getByLabel('Workspace', {exact: true});
    await check(workspace).toBeVisible();
    if (await workspace.inputValue() !== input.workspace) await workspace.selectOption(input.workspace);
    await conversation.click();
    await check(conversation).toHaveAttribute('aria-pressed', 'true');
    await check(control.getByText(/^(Автоматика разрешена|Управление у мастера)$/)).toBeVisible();
  }

  async function request(operation, method, click) {
    const [response] = await Promise.all([
      page.waitForResponse(item =>
        new URL(item.url()).pathname === `${prefix}/${operation}` && item.request().method() === method
      ),
      click(),
    ]);
    if (method === 'GET') {
      if (response.status() !== 200) throw new Error(`Reading ${operation} returned ${response.status()}`);
      return;
    }
    return {
      path: `${prefix}/${operation}`, status: response.status(), body: await response.json(),
      command: response.request().postDataJSON(), key: response.request().headers()['idempotency-key'],
    };
  }

  async function observe(state, reload) {
    if (reload) {
      await page.reload();
      await choose();
    } else {
      await request('messages', 'GET', () => button(history, 'Обновить сообщения').click());
      await request('control', 'GET', () => button(control, 'Обновить режим').click());
      await request('human-context', 'GET', () => button(native, 'Обновить контекст').click());
    }
    await check(conversation).toHaveAttribute('aria-pressed', 'true');
    await check(control.getByText(states[state.mode], {exact: true})).toBeVisible();
    await check(facts.getByText(state.fact, {exact: true})).toBeVisible();
    if (state.replaced) await check(facts.getByText(state.replaced, {exact: true})).toHaveCount(0);
    for (const message of state.messages) {
      const row = history.getByTestId(`message-${message.id}`);
      await check(row.getByText(message.text, {exact: true})).toBeVisible();
      await check(row.getByText(message.direction === 'INBOUND' ? 'Входящее' : 'Исходящее', {exact: true})).toBeVisible();
      if (message.delivery) {
        const status = deliveries[message.delivery] + (message.error ? ` · ${message.error}` : '');
        await check(row.getByText(status, {exact: true})).toBeVisible();
      }
    }
    await check(history.locator('ol.message-list > li')).toHaveCount(state.messages.length);
    emit({checkpoint: state.label, ...page.viewportSize(), reload, mode: state.mode,
      conversation: input.conversation, messages: state.messages.map(m => ({id: m.id, delivery: m.delivery}))});
  }

  await page.goto(input.origin);
  await page.getByLabel('Логин', {exact: true}).fill(input.login);
  await page.getByLabel('Пароль', {exact: true}).fill(input.password);
  await button(page, 'Войти').click();
  await choose();
  emit({result: 'ready'});

  for (;;) {
    const state = await read();
    await page.setViewportSize(desktop);
    if (state.phase === 'finish') {
      emit({result: 'finished'});
      break;
    }
    if (state.phase === 'observe') {
      for (const viewport of [desktop, narrow]) {
        await page.setViewportSize(viewport);
        await observe(state, false);
        if (state.reload) await observe(state, true);
      }
      emit({result: 'observed'});
    } else if (state.phase === 'takeover' || state.phase === 'resume') {
      await request('control', 'GET', () => button(control, 'Обновить режим').click());
      const label = state.phase === 'takeover' ? 'Забрать управление' : 'Разрешить автоматику';
      emit({result: await request(state.phase, 'POST', () => button(control, label).click())});
    } else if (state.phase === 'manual') {
      await history.getByLabel('Ручной текстовый ответ', {exact: true}).fill(state.text);
      emit({result: await request('messages', 'POST', () => button(history, 'Проверить и отправить').click())});
    } else if (state.phase === 'reconcile') {
      await request('human-context', 'GET', () => button(native, 'Обновить контекст').click());
      await native.getByLabel('Результат сверки', {exact: true}).selectOption('OWNER_TEXT');
      await native.getByLabel('Новый полный контекст', {exact: true}).fill(state.text);
      await native.getByLabel('Подтверждаю полную замену или отзыв прежнего контекста', {exact: true}).check();
      await native.getByLabel('Я сверил доступный контекст и существенные договорённости', {exact: true}).check();
      emit({result: await request('human-context/reconcile', 'POST',
        () => button(native, 'Сохранить сверенный контекст').click())});
    } else {
      throw new Error('Unexpected console checkpoint');
    }
  }
} finally {
  stdin.close();
  process.stdin.pause();
  await browser.close();
}
