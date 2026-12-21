import {readFileSync} from 'node:fs';
import {chromium, devices, expect} from '@playwright/test';

const input = JSON.parse(readFileSync(0, 'utf8'));
const check = expect.configure({timeout: 10_000});

async function checkCalendar(page) {
  const workspace = page.getByLabel('Workspace', {exact: true});
  await check(workspace).toBeVisible();
  if (await workspace.inputValue() !== input.workspace) await workspace.selectOption(input.workspace);
  await page.getByRole('button', {name: new RegExp(input.business)}).click();

  const calendar = page.getByRole('region', {name: 'Календарь мастера', exact: true});
  await calendar.getByRole('button', {name: 'Открыть календарь', exact: true}).click();
  await calendar.getByLabel('Дата календаря', {exact: true}).fill(input.day);
  const rows = calendar.getByRole('list', {name: 'Занятость дня', exact: true});
  await check(rows.getByRole('listitem')).toHaveCount(2);
  const works = [];
  for (const work of input.works) {
    const row = rows.getByTestId(`calendar-entry-${work.appointment}`);
    await check(row).toHaveAttribute('data-status', 'CONFIRMED');
    await check(row).toHaveAttribute('data-request-id', work.request_id);
    await check(row).toHaveAttribute('data-session-id', work.session_id);
    await check(row).toContainText(`Клиент №${work.client_id}`);
    await check(row.getByText(/^Визит /)).toContainText(work.visit_start);
    await check(row.getByText(/^Визит /)).toContainText(work.visit_end);
    await check(row.getByText(/^Занятость /)).toContainText(work.busy_start);
    await check(row.getByText(/^Занятость /)).toContainText(work.busy_end);
    await row.getByRole('button', {name: 'Открыть работу', exact: true}).click();

    const detail = calendar.getByRole('region', {name: 'Работа из календаря', exact: true});
    await check(detail).toContainText(`Клиент №${work.client_id}`);
    await check(detail.getByTestId('service-request-id')).toHaveText(work.request_id);
    await check(detail.getByTestId('service-order-id')).toHaveText(work.order_id);
    await check(detail.getByTestId('service-session-id')).toHaveText(work.session_id);
    await check(detail.getByText(`Принятые условия · ${work.quote_code}`, {exact: true})).toBeVisible();
    const booking = detail.getByRole('region', {name: 'Запись сейчас', exact: true});
    await check(booking).toHaveAttribute('data-session-id', work.session_id);
    await check(booking).toHaveAttribute('data-booking-id', work.appointment);
    await check(booking.getByText('Запись подтверждена.', {exact: true})).toBeVisible();
    await check(booking).toContainText(work.visit_start);
    await check(booking).toContainText(work.visit_end);
    await check(booking.getByTestId('payment-obligation')).toHaveCount(0);
    await detail.getByRole('button', {name: 'Закрыть работу', exact: true}).click();
    works.push({appointment: work.appointment, client: work.client_id, request: work.request_id,
      session: work.session_id, start: work.visit_start, end: work.visit_end,
      busy_start: work.busy_start, busy_end: work.busy_end, status: 'CONFIRMED'});
  }
  return works;
}

const browser = await chromium.launch();
try {
  for (const options of [
    {viewport: {width: 1280, height: 720}},
    {...devices['Pixel 5'], viewport: {width: 393, height: 727}},
  ]) {
    const context = await browser.newContext({...options, locale: 'ru-RU', timezoneId: input.timezone});
    const page = await context.newPage();
    const responses = [];
    page.on('response', async response => {
      const {pathname} = new URL(response.url());
      const endpoint = pathname.endsWith('/scheduling/day') ? 'day' : pathname.endsWith('/booking') ? 'booking' : null;
      if (!endpoint) return;
      const facts = {endpoint, status: response.status()};
      responses.push(facts);
      const payload = await response.json().catch(() => null);
      if (payload?.error) facts.error = payload.error.code;
      if (payload?.entries) facts.rows = payload.entries.length;
      if (payload?.booking) facts.booking = payload.booking.appointment_id;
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
          const works = await checkCalendar(page);
          console.log(JSON.stringify({...page.viewportSize(), phase, works}));
        } catch (error) {
          console.log(JSON.stringify({...page.viewportSize(), phase, failed: true,
            calendar_visible: await page.getByRole('region', {name: 'Календарь мастера'}).isVisible(),
            calendar_rows: await page.getByTestId(/^calendar-entry-/).count(),
            work_visible: await page.getByRole('region', {name: 'Работа из календаря'}).isVisible(),
            booking_selects: await page.getByTestId('booking-select').count(), responses}));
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
