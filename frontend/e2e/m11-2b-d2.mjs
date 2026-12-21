import {readFileSync} from 'node:fs';
import {chromium, devices, expect} from '@playwright/test';

const input = JSON.parse(readFileSync(0, 'utf8'));
const check = expect.configure({timeout: 10_000});

async function checkWork(work, ids, status, id, label) {
  await check(work.getByTestId('service-request-id')).toHaveText(ids.request_id);
  await check(work.getByTestId('service-order-id')).toHaveText(ids.order_id);
  await check(work.getByTestId('service-session-id')).toHaveText(ids.session_id);
  const booking = work.getByRole('region', {name: 'Запись сейчас', exact: true});
  await check(booking).toHaveAttribute('data-session-id', ids.session_id);
  await check(booking).toHaveAttribute('data-booking-id', id);
  await check(booking).toHaveAttribute('data-booking-status', status);
  await check(booking.getByText(label, {exact: true})).toBeVisible();
  return booking;
}

async function verify(page) {
  const workspace = page.getByLabel('Workspace', {exact: true});
  await check(workspace).toBeVisible();
  if (await workspace.inputValue() !== input.workspace) await workspace.selectOption(input.workspace);
  await page.getByRole('button', {name: new RegExp(input.business)}).click();

  const calendar = page.getByRole('region', {name: 'Календарь мастера', exact: true});
  await calendar.getByRole('button', {name: 'Открыть календарь', exact: true}).click();
  await calendar.getByLabel('Дата календаря', {exact: true}).fill(input.day);
  const active = calendar.getByRole('list', {name: 'Занятость дня', exact: true});
  await check(active.getByRole('listitem')).toHaveCount(2);
  const block = active.getByTestId(`calendar-entry-${input.block}`);
  await check(block).toHaveAttribute('data-status', 'BLOCKED');
  await check(block).toContainText('17:10');
  await check(block).toContainText('17:30');
  const appointment = active.getByTestId(`calendar-entry-${input.b.appointment}`);
  await check(appointment).toHaveAttribute('data-status', 'CONFIRMED');
  await check(appointment).toHaveAttribute('data-request-id', input.b.request_id);
  await check(appointment).toHaveAttribute('data-session-id', input.b.session_id);
  await check(appointment).toContainText(`Клиент №${input.b.client_id}`);
  await check(appointment.getByText(/^Визит /)).toContainText('16:00');
  await check(appointment.getByText(/^Визит /)).toContainText('17:05');
  await check(appointment.getByText(/^Занятость /)).toContainText('15:50');
  await check(appointment.getByText(/^Занятость /)).toContainText('17:10');
  await appointment.getByRole('button', {name: 'Открыть работу', exact: true}).click();
  const paidWork = calendar.getByRole('region', {name: 'Работа из календаря', exact: true});
  const paid = await checkWork(paidWork, input.b, 'CONFIRMED', input.b.appointment, 'Запись подтверждена.');
  await check(paidWork).toContainText(`Клиент №${input.b.client_id}`);
  await check(paid.getByTestId('payment-obligation')).toContainText('Получено 500 ₽');
  await paidWork.getByRole('button', {name: 'Закрыть работу', exact: true}).click();

  const dialogs = page.getByRole('region', {name: 'Диалоги', exact: true});
  const chat = dialogs.getByTestId(`conversation-${input.a.conversation_id}`);
  await check(chat).toContainText(`Клиент №${input.a.client_id}`);
  await chat.click();
  const history = page.getByRole('region', {name: 'История сообщений', exact: true});
  await check(history).toHaveAttribute('id', `conversation-${input.a.conversation_id}`);
  const picker = history.getByLabel('Сохранённая заявка', {exact: true});
  await check(picker.locator(`option[value="${input.a.request_id}"]`)).toHaveCount(1);
  if (await picker.inputValue() !== input.a.request_id) await picker.selectOption(input.a.request_id);
  const original = history.getByRole('region', {name: 'Работа клиента', exact: true});
  await checkWork(original, input.a, 'EXPIRED', input.a.hold, 'Срок удержания истёк.');
  return {appointment: input.b.appointment, b_client: input.b.client_id, visit: '16:00–17:05',
    block: input.block, block_time: '17:10–17:30', hold: input.a.hold, a_client: input.a.client_id,
    hold_status: 'EXPIRED'};
}

const chromiumBrowser = await chromium.launch();
try {
  for (const options of [
    {viewport: {width: 1280, height: 720}},
    {...devices['Pixel 5'], viewport: {width: 393, height: 727}},
  ]) {
    const context = await chromiumBrowser.newContext({...options, locale: 'ru-RU', timezoneId: input.timezone});
    const page = await context.newPage();
    const requests = [];
    page.on('response', async response => {
      const path = new URL(response.url()).pathname;
      const endpoint = ['scheduling/day', 'booking', 'payment-obligation'].find(part => path.endsWith(`/${part}`));
      if (!endpoint) return;
      const facts = {endpoint, status: response.status()};
      requests.push(facts);
      const body = await response.json().catch(() => null);
      if (body?.error) facts.error = body.error.code;
      if (body?.entries) facts.rows = body.entries.length;
      if (body?.booking) facts.outcome = body.booking.outcome;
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
          console.log(JSON.stringify({...page.viewportSize(), phase, ...await verify(page)}));
        } catch (error) {
          console.log(JSON.stringify({...page.viewportSize(), phase, failed: true, requests,
            calendar_visible: await page.getByRole('region', {name: 'Календарь мастера'}).isVisible(),
            booking_visible: await page.getByRole('region', {name: 'Запись сейчас'}).count(),
            booking_selects: await page.getByTestId('booking-select').count()}));
          throw error;
        }
      }
    } finally {
      await context.close();
    }
  }
} finally {
  await chromiumBrowser.close();
}
