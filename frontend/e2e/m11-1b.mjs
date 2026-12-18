import {readFileSync} from 'node:fs';
import {chromium, devices, expect} from '@playwright/test';

const fixture = JSON.parse(readFileSync(0, 'utf8'));
const check = expect.configure({timeout: 10_000});

async function checkWork(work) {
  await check(work.getByTestId('service-request-id')).toHaveText(fixture.request);
  await check(work.getByTestId('service-order-id')).toHaveText(fixture.order);
  await check(work.getByTestId('service-session-id')).toHaveText(fixture.session);
  await check(work.getByText(`Принятые условия · ${fixture.quote_code}`, {exact: true})).toBeVisible();
  const booking = work.getByRole('region', {name: 'Запись сейчас', exact: true});
  await check(booking).toHaveAttribute('data-session-id', fixture.session);
  await check(booking).toHaveAttribute('data-booking-id', fixture.appointment);
  await check(booking.getByText('Запись подтверждена.', {exact: true})).toBeVisible();
  await check(booking).toContainText(fixture.start_time);
  await check(booking).toContainText(fixture.end_time);
  const payment = booking.getByTestId('payment-obligation');
  if (!fixture.payment) {
    await check(payment).toHaveCount(0);
    await check(booking.locator('[data-fiscal-kind="PREPAYMENT"], [data-payment-status="PAID"]')).toHaveCount(0);
    return;
  }
  const amount = new Intl.NumberFormat('ru-RU', {maximumFractionDigits: 2}).format(fixture.payment.amount_minor / 100);
  await check(payment).toHaveAttribute('data-obligation-id', fixture.payment.obligation);
  await check(payment).toContainText(`Получено ${amount} ₽`);
  const receipt = booking.getByTestId(`fiscal-receipt-${fixture.payment.receipt}`);
  await check(receipt).toBeVisible();
  await check(receipt).toHaveAttribute('data-fiscal-kind', 'PREPAYMENT');
  await check(receipt).toHaveAttribute('data-fiscal-status', fixture.payment.receipt_status);
  await check(receipt).toHaveAttribute('data-source-movement-id', fixture.payment.movement);
}

async function openBusiness(page) {
  const workspace = page.getByLabel('Workspace', {exact: true});
  await check(workspace).toBeVisible();
  if (await workspace.inputValue() !== fixture.workspace) await workspace.selectOption(fixture.workspace);
  await page.getByRole('button', {name: new RegExp(fixture.business)}).click();
}

async function openConversation(page) {
  const dialogs = page.getByRole('region', {name: 'Диалоги', exact: true});
  const chat = dialogs.getByTestId(`conversation-${fixture.conversation}`);
  await check(chat).toContainText(`Клиент №${fixture.client}`);
  await chat.click();
  const history = page.getByRole('region', {name: 'История сообщений', exact: true});
  await check(history).toHaveAttribute('id', `conversation-${fixture.conversation}`);
  const picker = history.getByLabel('Сохранённая заявка', {exact: true});
  await check(picker.locator('option')).toHaveCount(2);
  if (await picker.inputValue() !== fixture.request) await picker.selectOption(fixture.request);
  const work = history.getByRole('region', {name: 'Работа клиента', exact: true});
  await check(work.getByTestId('service-request-id')).toHaveText(fixture.request);
  return {history, work};
}

async function checkClarification(page) {
  await openBusiness(page);
  const {work} = await openConversation(page);
  const quote = work.getByRole('region', {name: 'Предложение клиенту', exact: true});
  await check(quote.getByTestId('quote-text')).toHaveCount(0);
  await check(quote.getByTestId('quote-agreement')).toHaveCount(0);
  if (!fixture.approval) await check(quote.getByText(/^Уточните точную цену/)).toBeVisible();
  const open = work.getByRole('button', {name: 'Открыть решение мастера', exact: true});
  await check(open).toBeEnabled();
  const loaded = page.waitForResponse(item => item.request().method() === 'POST' &&
    new URL(item.url()).pathname === fixture.approval_url);
  await open.click();
  const response = await loaded;
  expect(response.status()).toBe(200);
  const card = await response.json();
  expect(card).toMatchObject({request_id: fixture.request, status: 'PENDING',
    basis: {amount_minor: null, price_range: null, occupied_minutes: 90}});
  if (fixture.approval) expect(card.approval_id).toBe(fixture.approval);
  const detail = page.getByTestId(`approval-detail-${card.approval_id}`);
  await check(detail.getByLabel('Цена, ₽')).toBeEnabled();
  return {approval: card.approval_id, status: card.status};
}

async function checkApproval(page, decide) {
  await openBusiness(page);
  const queue = page.getByRole('region', {name: 'Решения по заявкам', exact: true});
  const card = queue.getByTestId(`approval-${fixture.approval}`);
  await check(card).toContainText('Ожидает решения мастера');
  await check(queue.getByTestId(/^approval-[0-9a-f]{8}-/)).toHaveCount(1);
  await card.click();
  const detail = queue.getByTestId(`approval-detail-${fixture.approval}`);
  await check(detail).toContainText('90 мин');
  if (fixture.mode === 'owner_wait') {
    await check(card.getByTestId(`owner-wait-${fixture.approval}`)).toContainText('Напоминание мастеру');
    await check(detail.getByRole('region', {name: 'Внутренние напоминания'}).getByRole('listitem')).toHaveCount(1);
    return {approval: fixture.approval, status: 'PENDING', internal_reminders: 1};
  }
  const price = detail.getByLabel('Цена, ₽', {exact: true});
  await check(price).toBeEnabled();
  await check(detail.getByLabel('Длительность следующего сеанса, мин')).toHaveCount(0);
  if (!decide) return {approval: fixture.approval, status: 'PENDING'};

  await price.fill((fixture.set_price_minor / 100).toFixed(2).replace('.', ','));
  const posted = page.waitForResponse(item => item.request().method() === 'POST' &&
    new URL(item.url()).pathname === fixture.approval_url);
  await detail.getByRole('button', {name: 'Подтвердить условия', exact: true}).click();
  const response = await posted;
  expect(response.status()).toBe(200);
  const accepted = await response.json();
  expect(accepted).toMatchObject({approval_id: fixture.approval, request_id: fixture.request, status: 'APPROVED',
    decision: {terms: {amount_minor: fixture.set_price_minor, occupied_minutes: 90}}});
  return {approval: fixture.approval, status: accepted.status, decision: accepted.decision.decision_id};
}

async function checkBooking(page) {
  await openBusiness(page);
  const calendar = page.getByRole('region', {name: 'Календарь мастера', exact: true});
  await calendar.getByRole('button', {name: 'Открыть календарь', exact: true}).click();
  await calendar.getByLabel('Дата календаря', {exact: true}).fill(fixture.day);
  const visit = calendar.getByTestId(`calendar-entry-${fixture.appointment}`);
  await check(visit).toHaveAttribute('data-status', 'CONFIRMED');
  await check(visit).toHaveAttribute('data-request-id', fixture.request);
  await check(visit).toHaveAttribute('data-session-id', fixture.session);
  await check(visit).toContainText(`Клиент №${fixture.client}`);
  await check(visit).toContainText(fixture.start_time);
  await check(visit).toContainText(fixture.end_time);
  await visit.getByRole('button', {name: 'Открыть работу', exact: true}).click();
  const calendarWork = calendar.getByRole('region', {name: 'Работа из календаря', exact: true});
  await check(calendarWork).toContainText(`Клиент №${fixture.client}`);
  await checkWork(calendarWork);
  await calendarWork.getByRole('button', {name: 'Закрыть работу', exact: true}).click();

  const {history, work} = await openConversation(page);
  await check(history.getByTestId(`message-${fixture.confirmation}`)).toContainText(fixture.confirmation_text);
  await check(history.getByTestId(`message-${fixture.reminder}`)).toContainText(fixture.reminder_text);
  await checkWork(work);
  return {session: fixture.session, appointment: fixture.appointment,
    amount_minor: fixture.payment?.amount_minor ?? null, receipt: fixture.payment?.receipt ?? null};
}

const browser = await chromium.launch();
try {
  for (const [profile, options] of [
    ['desktop', {viewport: {width: 1280, height: 720}}],
    ['narrow', {...devices['Pixel 5'], viewport: {width: 393, height: 727}}],
  ]) {
    const context = await browser.newContext({...options, locale: 'ru-RU', timezoneId: fixture.timezone});
    try {
      const page = await context.newPage();
      await page.goto(fixture.origin);
      await page.getByLabel('Логин', {exact: true}).fill(fixture.login);
      await page.getByLabel('Пароль', {exact: true}).fill(fixture.password);
      await page.getByRole('button', {name: 'Войти', exact: true}).click();
      await check(page.getByText('ACTIVE SESSION', {exact: true})).toBeVisible();
      expect(page.viewportSize()).toEqual(options.viewport);
      for (const phase of ['initial', 'reload']) {
        if (phase === 'reload') await page.reload();
        let evidence;
        if (fixture.mode === 'clarification') evidence = await checkClarification(page);
        else if (['approval', 'owner_wait'].includes(fixture.mode)) {
          evidence = await checkApproval(page, fixture.mode === 'approval' && profile === 'narrow' && phase === 'reload');
        }
        else evidence = await checkBooking(page);
        console.log(JSON.stringify({profile, phase, viewport: page.viewportSize(), client: fixture.client,
          request: fixture.request, ...evidence}));
      }
    } finally {
      await context.close();
    }
  }
} finally {
  await browser.close();
}
