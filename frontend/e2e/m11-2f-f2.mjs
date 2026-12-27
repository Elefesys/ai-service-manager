import {createInterface} from 'node:readline';
import {chromium, expect} from '@playwright/test';

const stdin = createInterface({input: process.stdin, crlfDelay: Infinity});
const lines = stdin[Symbol.asyncIterator]();
const read = async () => JSON.parse((await lines.next()).value);
const emit = row => console.log(JSON.stringify(row));
const checkpoint = (name, result = {}) => emit({checkpoint: name, result});
const desktop = {width: 1280, height: 720};
const narrow = {width: 393, height: 727};
const check = expect.configure({timeout: 10_000});
const input = await read();
const browser = await chromium.launch();

try {
  const context = await browser.newContext({viewport: desktop, locale: 'ru-RU', timezoneId: input.timezone});
  const page = await context.newPage();
  page.setDefaultTimeout(10_000);
  const calendar = page.getByRole('region', {name: 'Календарь мастера', exact: true});
  const active = calendar.getByRole('list', {name: 'Занятость дня', exact: true});
  const history = calendar.getByRole('region', {name: 'История календаря', exact: true});
  const work = calendar.getByRole('region', {name: 'Работа из календаря', exact: true});
  const booking = work.getByRole('region', {name: 'Запись сейчас', exact: true});
  const payments = booking.getByRole('region', {name: 'Поступления и возвраты', exact: true});
  const receipts = booking.getByRole('region', {name: 'Тестовые чеки', exact: true});
  const payment = payments.getByTestId(`payment-entry-${input.payment_id}`);
  const row = list => list.getByTestId(`calendar-entry-${input.appointment}`);

  async function open(cancelled, reload = true) {
    if (reload) await page.reload();
    const workspace = page.getByLabel('Workspace', {exact: true});
    await check(workspace).toBeVisible();
    if (await workspace.inputValue() !== input.workspace) await workspace.selectOption(input.workspace);
    await page.getByRole('button', {name: new RegExp(input.business)}).click();
    await calendar.getByRole('button', {name: 'Открыть календарь', exact: true}).click();
    await calendar.getByLabel('Дата календаря', {exact: true}).fill(input.day);
    await row(cancelled ? history : active).getByRole('button', {name: 'Открыть работу', exact: true}).click();
  }

  async function verify(phase, cancelled, reload, refund) {
    const appointment = row(cancelled ? history : active);
    const status = cancelled ? 'CANCELLED' : 'CONFIRMED';
    await check(active.getByRole('listitem')).toHaveCount(cancelled ? 0 : 1);
    await check(history.getByRole('listitem')).toHaveCount(cancelled ? 1 : 0);
    await check(appointment).toHaveAttribute('data-status', status);
    await check(appointment).toHaveAttribute('data-request-id', input.request_id);
    await check(appointment).toHaveAttribute('data-session-id', input.session_id);
    await check(appointment.getByText(/^Визит /)).toContainText('10:00–11:05');
    await check(appointment.getByText(/^Занятость /)).toContainText('09:50–11:10');
    await check(work.getByTestId('service-request-id')).toHaveText(input.request_id);
    await check(work.getByTestId('service-order-id')).toHaveText(input.order_id);
    await check(work.getByTestId('service-session-id')).toHaveText(input.session_id);
    await check(work).toContainText(`Клиент №${input.client_id}`);
    await check(booking).toHaveAttribute('data-booking-id', input.appointment);
    await check(booking).toHaveAttribute('data-booking-status', status);
    await check(booking).toHaveAttribute('data-session-id', input.session_id);
    if (cancelled) {
      await check(appointment).toContainText(input.cancel_reason);
      await check(booking.getByText('Запись отменена.', {exact: true})).toBeVisible();
      const details = booking.locator('details').filter({hasText: 'История записи'});
      if (!await details.evaluate(element => element.open)) {
        await details.getByText('История записи', {exact: true}).click();
      }
      await check(details.getByText(input.cancel_reason, {exact: true})).toBeVisible();
    }

    const summary = booking.getByTestId('payment-obligation');
    await check(summary).toHaveAttribute('data-obligation-id', input.obligation);
    await check(summary).toContainText('Получено 500 ₽');
    await check(payment).toHaveAttribute('data-payment-entry-kind', 'PAYMENT');
    await check(payment).toContainText('Поступление 500 ₽');
    await check(payment).toContainText('ЮKassa');
    const value = label => payment.getByText(label, {exact: true}).locator('xpath=following-sibling::dd[1]');
    await check(value('Возвращено')).toHaveText(refund ? '500 ₽' : '0 ₽');
    await check(value('В резерве')).toHaveText('0 ₽');
    await check(value('Доступно')).toHaveText(refund ? '0 ₽' : '500 ₽');
    await check(payments.getByRole('listitem')).toHaveCount(refund ? 2 : 1);
    const prepayment = receipts.getByTestId(`fiscal-receipt-${input.prepayment_receipt}`);
    await check(prepayment).toHaveAttribute('data-fiscal-kind', 'PREPAYMENT');
    await check(prepayment).toHaveAttribute('data-fiscal-status', 'REQUIRED');
    await check(prepayment).toHaveAttribute('data-source-movement-id', input.payment_id);
    await check(receipts.getByRole('listitem')).toHaveCount(refund ? 2 : 1);
    if (refund) {
      await check(summary).toContainText('Возвращено 500 ₽');
      const returned = payments.getByTestId(`payment-entry-${refund.intent}`);
      await check(returned).toHaveAttribute('data-payment-entry-status', 'SUCCEEDED');
      await check(returned).toContainText('Возврат подтверждён');
      await check(returned).toContainText(input.refund_reason);
      await check(payment.getByRole('button', {name: 'Вернуть деньги', exact: true})).toHaveCount(0);
      const receipt = receipts.getByTestId(`fiscal-receipt-${refund.receipt}`);
      await check(receipt).toHaveAttribute('data-fiscal-kind', 'REFUND');
      await check(receipt).toHaveAttribute('data-fiscal-status', 'REQUIRED');
      await check(receipt).toHaveAttribute('data-source-movement-id', refund.movement);
      await check(receipt).toHaveAttribute('data-related-movement-id', input.payment_id);
      await check(receipt).toHaveAttribute('data-related-receipt-id', input.prepayment_receipt);
    }
    emit({phase, ...page.viewportSize(), reload, status, appointment: input.appointment,
      session: input.session_id, payment: input.payment_id, received_minor: 50_000, refunded_minor: refund ? 50_000 : 0});
  }

  async function bothWidths(phase, cancelled, refund) {
    for (const viewport of [desktop, narrow]) {
      await page.setViewportSize(viewport);
      await verify(phase, cancelled, false, refund);
    }
    for (const viewport of [desktop, narrow]) {
      await page.setViewportSize(viewport);
      await open(cancelled);
      await verify(phase, cancelled, true, refund);
    }
    await page.setViewportSize(desktop);
  }

  async function post(path, click) {
    const [response] = await Promise.all([
      page.waitForResponse(item => new URL(item.url()).pathname === path && item.request().method() === 'POST'),
      click(),
    ]);
    return {status: response.status(), body: await response.json(),
      key: response.request().headers()['idempotency-key'], command: response.request().postDataJSON()};
  }

  await page.goto(input.origin);
  await page.getByLabel('Логин', {exact: true}).fill(input.login);
  await page.getByLabel('Пароль', {exact: true}).fill(input.password);
  await page.getByRole('button', {name: 'Войти', exact: true}).click();
  await open(false, false);
  await bothWidths('original', false);
  checkpoint('original');

  expect((await read()).phase).toBe('cancel');
  await booking.getByRole('button', {name: 'Отменить визит', exact: true}).click();
  await booking.getByLabel('Причина отмены', {exact: true}).fill(input.cancel_reason);
  const cancelled = await post(input.cancel_path, () =>
    booking.getByRole('button', {name: 'Подтвердить отмену', exact: true}).click());
  checkpoint('cancel', cancelled);

  expect((await read()).phase).toBe('refund');
  await bothWidths('cancelled', true);
  await payment.getByRole('button', {name: 'Вернуть деньги', exact: true}).click();
  const form = payments.getByRole('form', {name: 'Возврат', exact: true});
  await form.getByLabel('Сумма, ₽', {exact: true}).fill('500');
  await form.getByLabel('Основание', {exact: true}).fill(input.refund_reason);
  const requested = await post(input.refund_path, () =>
    form.getByRole('button', {name: 'Подтвердить возврат', exact: true}).click());
  checkpoint('refund', requested);

  const pending = await read();
  expect(pending.phase).toBe('pending');
  await check(payments.getByText('Решение о возврате сохранено.', {exact: true})).toBeVisible();
  await check(payments.getByTestId(`payment-entry-${pending.intent}`)).toHaveAttribute('data-payment-entry-status', 'PENDING');
  await check(payment.getByRole('button', {name: 'Вернуть деньги', exact: true})).toHaveCount(0);
  emit({phase: 'pending', ...page.viewportSize(), intent: pending.intent, status: 'PENDING'});
  checkpoint('pending');

  const returned = await read();
  expect(returned.phase).toBe('returned');
  await bothWidths('returned', true, returned);
  checkpoint('returned');
} finally {
  stdin.close();
  process.stdin.pause();
  await browser.close();
}
