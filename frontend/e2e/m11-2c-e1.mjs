import {readFileSync} from 'node:fs';
import {chromium, devices, expect} from '@playwright/test';

const input = JSON.parse(readFileSync(0, 'utf8'));
const check = expect.configure({timeout: 10_000});

async function checkWork(work, ids, status, bookingId) {
  await check(work).toContainText(`Клиент №${ids.client_id}`);
  await check(work.getByTestId('service-request-id')).toHaveText(ids.request_id);
  await check(work.getByTestId('service-order-id')).toHaveText(ids.order_id);
  await check(work.getByTestId('service-session-id')).toHaveText(ids.session_id);
  const booking = work.getByRole('region', {name: 'Запись сейчас', exact: true});
  await check(booking).toHaveAttribute('data-session-id', ids.session_id);
  await check(booking).toHaveAttribute('data-booking-id', bookingId);
  await check(booking).toHaveAttribute('data-booking-status', status);
  const payment = booking.getByTestId('payment-obligation');
  await check(payment).toHaveAttribute('data-obligation-id', ids.obligation);
  await check(payment).toContainText('Получено 500 ₽');
  return booking;
}

async function verify(page) {
  const workspace = page.getByLabel('Workspace', {exact: true});
  await check(workspace).toBeVisible();
  if (await workspace.inputValue() !== input.workspace) await workspace.selectOption(input.workspace);
  await page.getByRole('button', {name: new RegExp(input.business)}).click();

  const attention = page.getByRole('region', {name: 'Требует внимания', exact: true});
  const reviews = attention.getByRole('region', {name: 'Поступления на разбор', exact: true});
  await check(reviews.locator('[data-review-id]')).toHaveCount(1);
  const task = reviews.locator(`[data-review-id="${input.task}"]`);
  await check(task).toBeVisible();
  await check(task).toContainText('Получено 500 ₽');
  await check(task).toContainText('Срок удержания истёк.');
  await task.getByRole('button', {name: 'Открыть работу', exact: true}).click();
  const late = reviews.getByRole('region', {name: 'Работа из поступления', exact: true});
  const expired = await checkWork(late, input.a, 'EXPIRED', input.a.hold);
  const original = expired.getByRole('region', {name: 'Исходное удержание', exact: true});
  await check(original).toHaveAttribute('data-hold-id', input.a.hold);
  await check(original).toContainText('Визит по этому удержанию не подтверждён. Срок удержания истёк.');
  await check(original).toContainText('16:00–17:05');
  await check(expired.getByText('Срок исходного удержания').locator('time')).toHaveAttribute('datetime', input.a.deadline);
  await check(expired.getByTestId(`payment-entry-${input.a.movement}`)).toContainText('ЮKassa');
  await check(expired.getByText('Запись подтверждена.', {exact: true})).toHaveCount(0);
  await late.getByRole('button', {name: 'Закрыть работу', exact: true}).click();

  const calendar = page.getByRole('region', {name: 'Календарь мастера', exact: true});
  await calendar.getByRole('button', {name: 'Открыть календарь', exact: true}).click();
  await calendar.getByLabel('Дата календаря', {exact: true}).fill(input.day);
  const occupancy = calendar.getByRole('list', {name: 'Занятость дня', exact: true});
  await check(occupancy.getByRole('listitem')).toHaveCount(1);
  const entry = occupancy.getByTestId(`calendar-entry-${input.b.appointment}`);
  await check(entry).toHaveAttribute('data-status', 'CONFIRMED');
  await check(entry).toHaveAttribute('data-request-id', input.b.request_id);
  await check(entry).toHaveAttribute('data-session-id', input.b.session_id);
  await check(entry.getByText(/^Визит /)).toContainText('16:00');
  await check(entry.getByText(/^Визит /)).toContainText('17:05');
  await check(entry.getByText(/^Занятость /)).toContainText('15:50');
  await check(entry.getByText(/^Занятость /)).toContainText('17:10');
  await entry.getByRole('button', {name: 'Открыть работу', exact: true}).click();
  const paid = calendar.getByRole('region', {name: 'Работа из календаря', exact: true});
  const confirmed = await checkWork(paid, input.b, 'CONFIRMED', input.b.appointment);
  await check(confirmed.getByText('Запись подтверждена.', {exact: true})).toBeVisible();

  return {
    task: input.task, hold: input.a.hold, deadline: input.a.deadline, a_order: input.a.order_id,
    a_status: 'EXPIRED', a_reason: 'HOLD_EXPIRED', a_received_minor: 50000,
    appointment: input.b.appointment, b_client: input.b.client_id, b_order: input.b.order_id,
    visit: '16:00–17:05', occupied: '15:50–17:10', b_received_minor: 50000,
  };
}

const browser = await chromium.launch();
try {
  for (const options of [
    {viewport: {width: 1280, height: 720}},
    {...devices['Pixel 5'], viewport: {width: 393, height: 727}},
  ]) {
    const context = await browser.newContext({...options, locale: 'ru-RU', timezoneId: input.timezone});
    const page = await context.newPage();
    const mutations = [];
    const endpoints = [];
    const root = `/api/v1/workspaces/${input.workspace}/businesses/${input.business}`;
    page.on('request', request => {
      const path = new URL(request.url()).pathname;
      if (path.startsWith(`${root}/`) && request.method() !== 'GET') mutations.push(path);
    });
    page.on('response', response => {
      const path = new URL(response.url()).pathname;
      const endpoint = ['payment-reconciliation-reviews', 'scheduling/conflicts', 'scheduling/day',
        'booking', 'payment-obligation', 'payment-activity'].find(name => path.endsWith(`/${name}`));
      if (endpoint) endpoints.push({endpoint, status: response.status()});
    });
    try {
      await page.goto(input.origin);
      await page.getByLabel('Логин', {exact: true}).fill(input.login);
      await page.getByLabel('Пароль', {exact: true}).fill(input.password);
      await page.getByRole('button', {name: 'Войти', exact: true}).click();
      expect(page.viewportSize()).toEqual(options.viewport);
      for (const phase of ['initial', 'reload']) {
        try {
          if (phase === 'reload') await page.reload();
          const result = await verify(page);
          expect(mutations).toEqual([]);
          console.log(JSON.stringify({...page.viewportSize(), phase, ...result}));
        } catch (error) {
          console.log(JSON.stringify({...page.viewportSize(), phase, failed: true, endpoints}));
          throw error;
        }
      }
    } finally {
      await context.close();
    }
  }
} finally {
  await browser.close();
}
