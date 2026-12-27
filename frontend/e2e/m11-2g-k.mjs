import {createInterface} from 'node:readline';
import {chromium, expect} from '@playwright/test';

const stdin = createInterface({input: process.stdin, crlfDelay: Infinity});
const lines = stdin[Symbol.asyncIterator]();
const read = async () => JSON.parse((await lines.next()).value);
const emit = row => console.log(JSON.stringify(row));
const desktop = {width: 1280, height: 720};
const narrow = {width: 393, height: 727};
const check = expect.configure({timeout: 10_000});
const input = await read();
const browser = await chromium.launch();

try {
  const context = await browser.newContext({viewport: desktop, locale: 'ru-RU', timezoneId: input.timezone});
  const page = await context.newPage();
  page.setDefaultTimeout(10_000);
  const queue = page.getByRole('region', {name: 'Чеки в Action Center', exact: true});
  const taskCard = queue.getByRole('region', {name: 'Карточка чека из Action Center', exact: true});
  const calendar = page.getByRole('region', {name: 'Календарь мастера', exact: true});
  const active = calendar.getByRole('list', {name: 'Занятость дня', exact: true});
  const history = calendar.getByRole('region', {name: 'История календаря', exact: true});
  const work = calendar.getByRole('region', {name: 'Работа из календаря', exact: true});
  const booking = panel => panel.getByRole('region', {name: 'Запись сейчас', exact: true});
  const payments = panel => booking(panel).getByRole('region', {name: 'Поступления и возвраты', exact: true});
  const payment = panel => payments(panel).getByTestId(`payment-entry-${input.payment}`);
  const receiptRow = (panel, id) => booking(panel).getByTestId(`fiscal-receipt-${id}`);
  const calendarRow = cancelled => (cancelled ? history : active).getByTestId(`calendar-entry-${input.appointment}`);
  const task = id => queue.getByTestId(`fiscal-task-${id}`);
  const button = (scope, name) => scope.getByRole('button', {name, exact: true});

  async function chooseBusiness() {
    const workspace = page.getByLabel('Workspace', {exact: true});
    await check(workspace).toBeVisible();
    if (await workspace.inputValue() !== input.workspace) await workspace.selectOption(input.workspace);
    await page.getByRole('button', {name: new RegExp(input.business)}).click();
  }

  async function openCalendar(cancelled) {
    const open = button(calendar, 'Открыть календарь');
    if (await open.isVisible()) await open.click();
    await calendar.getByLabel('Дата календаря', {exact: true}).fill(input.day);
    await button(calendarRow(cancelled), 'Открыть работу').click();
    const row = calendarRow(cancelled);
    await check(active.getByRole('listitem')).toHaveCount(cancelled ? 0 : 1);
    await check(history.getByRole('listitem')).toHaveCount(cancelled ? 1 : 0);
    await check(row).toHaveAttribute('data-status', cancelled ? 'CANCELLED' : 'CONFIRMED');
    await check(row).toHaveAttribute('data-request-id', input.request_id);
    await check(row).toHaveAttribute('data-session-id', input.session_id);
    await check(row.getByText(/^Визит /)).toContainText('10:00–11:05');
    await check(row.getByText(/^Занятость /)).toContainText('09:50–11:10');
    if (cancelled) await check(row).toContainText(input.cancel_reason);
    await check(work.getByTestId('service-request-id')).toHaveText(input.request_id);
    await check(work.getByTestId('service-order-id')).toHaveText(input.order_id);
    await check(work.getByTestId('service-session-id')).toHaveText(input.session_id);
    await check(work).toContainText(`Клиент №${input.client_id}`);
  }

  async function verifyPayment(panel, cancelled, returned, intent) {
    const visit = booking(panel);
    await check(visit).toHaveAttribute('data-booking-id', input.appointment);
    await check(visit).toHaveAttribute('data-booking-status', cancelled ? 'CANCELLED' : 'CONFIRMED');
    await check(visit).toHaveAttribute('data-session-id', input.session_id);
    const obligation = visit.getByTestId('payment-obligation');
    await check(obligation).toHaveAttribute('data-obligation-id', input.obligation);
    await check(obligation).toContainText('Получено 500 ₽');
    const original = payment(panel);
    await check(original).toHaveAttribute('data-payment-entry-kind', 'PAYMENT');
    await check(original).toContainText('Поступление 500 ₽');
    const value = label => original.getByText(label, {exact: true}).locator('xpath=following-sibling::dd[1]');
    await check(value('Возвращено')).toHaveText(returned ? '500 ₽' : '0 ₽');
    await check(value('В резерве')).toHaveText('0 ₽');
    await check(value('Доступно')).toHaveText(returned ? '0 ₽' : '500 ₽');
    if (returned) {
      await check(obligation).toContainText('Возвращено 500 ₽');
      const refund = payments(panel).getByTestId(`payment-entry-${intent}`);
      await check(refund).toHaveAttribute('data-payment-entry-status', 'SUCCEEDED');
      await check(refund).toContainText(input.refund_reason);
      await check(button(original, 'Вернуть деньги')).toHaveCount(0);
    }
  }

  function field(row, label) {
    return row.getByText(label, {exact: true}).locator('xpath=following-sibling::dd[1]');
  }

  const statusText = {
    REQUIRED: 'требуется', WAITING: 'в ожидании', FAILED: 'ошибка',
    REGISTERED: 'зарегистрирован, ждём передачи', DELIVERED: 'передан клиенту',
    REVIEW: 'нужно проверить время возврата',
  };

  async function verifyReceiptText(row, receipt) {
    const kind = receipt.kind === 'REFUND' ? 'возврат' : 'предоплату';
    const status = statusText[receipt.status] + (receipt.overdue ? ' · срок истёк' : '');
    await check(row.getByText(`Тестовый чек на ${kind} 500 ₽ — ${status}`, {exact: true})).toBeVisible();
    if (receipt.due_at) {
      await check(field(row, 'Срок').locator('time')).toHaveAttribute('datetime', receipt.due_at);
      await check(field(row, 'Ответственный')).toHaveText(receipt.responsible_id);
    } else {
      await check(field(row, 'Срок')).toHaveText('Не задан');
      await check(field(row, 'Ответственный')).toHaveText('Не назначен');
    }
  }

  async function verifyReceipt(panel, receipt) {
    const row = receiptRow(panel, receipt.id);
    await check(row).toHaveAttribute('data-fiscal-kind', receipt.kind);
    await check(row).toHaveAttribute('data-fiscal-status', receipt.status);
    await check(row).toHaveAttribute('data-source-movement-id', receipt.source_movement_id);
    if (receipt.related_movement_id) {
      await check(row).toHaveAttribute('data-related-movement-id', receipt.related_movement_id);
      await check(row).toHaveAttribute('data-related-receipt-id', receipt.related_receipt_id);
    }
    await verifyReceiptText(row, receipt);
    if (receipt.status === 'FAILED') {
      await check(row.getByText('Тестовая процедура завершилась ошибкой.', {exact: true})).toBeVisible();
    }
    if (receipt.status === 'REVIEW') {
      await check(row.getByText('Не удалось подтвердить время возврата для выбора профиля и срока чека.',
        {exact: true})).toBeVisible();
    }
    for (const [prefix, label, author] of [
      ['registered', 'Зарегистрирован', 'Автор регистрации'],
      ['delivered', 'Передан клиенту', 'Автор передачи'],
    ]) {
      if (receipt[`${prefix}_at`]) {
        await check(field(row, label).locator('time')).toHaveAttribute('datetime', receipt[`${prefix}_at`]);
        await check(field(row, author)).toHaveText(receipt[`${prefix}_by`]);
      }
    }
  }

  async function readQueue(expected) {
    await check(queue).toHaveAttribute('aria-busy', 'false');
    const close = button(taskCard, 'Закрыть карточку чека');
    if (await close.isVisible()) await close.click();
    await button(queue, 'Обновить задачи по чекам').click();
    await check(queue).toHaveAttribute('aria-busy', 'false');
    await check(queue.getByRole('alert')).toHaveCount(0);
    await check(queue.getByRole('listitem')).toHaveCount(expected.length);
    for (const id of expected) await check(task(id)).toHaveCount(1);
    if (!expected.length) await check(queue.getByText('Задач по чекам нет.', {exact: true})).toBeVisible();
  }

  async function observe(state, reload) {
    const {receipt, task_ids, cancelled, returned, intent, label} = state;
    if (reload) {
      await page.reload();
      await chooseBusiness();
    }
    await readQueue(task_ids);
    const listed = task_ids.includes(receipt.id);
    if (listed) {
      await verifyReceiptText(task(receipt.id), receipt);
      await button(task(receipt.id), 'Открыть карточку чека').click();
      await verifyReceipt(taskCard, receipt);
      await verifyPayment(taskCard, cancelled, returned, intent);
    } else {
      await check(task(receipt.id)).toHaveCount(0);
    }
    await openCalendar(cancelled);
    await verifyReceipt(work, receipt);
    await verifyPayment(work, cancelled, returned, intent);
    emit({checkpoint: label, ...page.viewportSize(), reload, status: receipt.status, overdue: receipt.overdue,
      appointment: input.appointment, session: input.session_id, payment: input.payment,
      visit_status: cancelled ? 'CANCELLED' : 'CONFIRMED', receipt: receipt.id, task: listed ? receipt.id : null});
  }

  async function post(path, click, proof) {
    const [response] = await Promise.all([
      page.waitForResponse(item => new URL(item.url()).pathname === path && item.request().method() === 'POST'),
      click(),
    ]);
    const command = response.request().postDataJSON();
    if (command.evidence_token !== proof) throw new Error('The fiscal form did not submit the supplied proof');
    delete command.evidence_token;
    return {status: response.status(), body: await response.json(), command,
      key: response.request().headers()['idempotency-key']};
  }

  const forms = {
    WAIT: ['Начать оформление', 'Подтвердить начало'],
    FAIL: ['Отметить ошибку', 'Сохранить ошибку'],
    REGISTER: ['Зарегистрировать чек', 'Подтвердить регистрацию'],
    DELIVER: ['Отметить передачу', 'Подтвердить передачу'],
  };

  await page.goto(input.origin);
  await page.getByLabel('Логин', {exact: true}).fill(input.login);
  await page.getByLabel('Пароль', {exact: true}).fill(input.password);
  await button(page, 'Войти').click();
  await chooseBusiness();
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
    } else if (state.phase === 'fiscal') {
      await readQueue(state.task_ids);
      await button(task(state.id), 'Открыть карточку чека').click();
      const row = receiptRow(taskCard, state.id);
      const [launch, submit] = forms[state.action];
      await button(row, launch).click();
      if (state.proof) await row.getByLabel('Идентификатор тестового доказательства', {exact: true}).fill(state.proof);
      emit({result: await post(`${input.fiscal_path}/${state.id}`, () => button(row, submit).click(), state.proof)});
    } else if (state.phase === 'cancel') {
      await openCalendar(false);
      await button(booking(work), 'Отменить визит').click();
      await booking(work).getByLabel('Причина отмены', {exact: true}).fill(input.cancel_reason);
      emit({result: await post(input.cancel_path, () => button(booking(work), 'Подтвердить отмену').click())});
    } else if (state.phase === 'refund') {
      await openCalendar(true);
      await button(payment(work), 'Вернуть деньги').click();
      const form = payments(work).getByRole('form', {name: 'Возврат', exact: true});
      await form.getByLabel('Сумма, ₽', {exact: true}).fill('500');
      await form.getByLabel('Основание', {exact: true}).fill(input.refund_reason);
      emit({result: await post(input.refund_path, () => button(form, 'Подтвердить возврат').click())});
    } else {
      throw new Error('Unexpected console checkpoint');
    }
  }
} finally {
  stdin.close();
  process.stdin.pause();
  await browser.close();
}
