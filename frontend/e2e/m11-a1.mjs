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
  await check(booking.getByTestId('payment-obligation')).toContainText(/Получено 500\s*₽/);
  const receipt = booking.getByTestId(`fiscal-receipt-${fixture.receipt}`);
  await check(receipt).toBeVisible();
  await check(receipt).toHaveAttribute('data-fiscal-kind', 'PREPAYMENT');
  await check(receipt).toHaveAttribute('data-fiscal-status', fixture.receipt_status);
  await check(receipt).toHaveAttribute('data-source-movement-id', fixture.movement);
}

async function checkBothPaths(page, profile, phase) {
  const workspace = page.getByLabel('Workspace', {exact: true});
  await check(workspace).toBeVisible();
  if (await workspace.inputValue() !== fixture.workspace) await workspace.selectOption(fixture.workspace);
  await page.getByRole('button', {name: new RegExp(fixture.business)}).click();

  const calendar = page.getByRole('region', {name: 'Календарь мастера', exact: true});
  console.log(JSON.stringify({profile, phase, opening: 'calendar'}));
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

  console.log(JSON.stringify({profile, phase, opening: 'conversation'}));
  const dialogs = page.getByRole('region', {name: 'Диалоги', exact: true});
  const chat = dialogs.getByTestId(`conversation-${fixture.conversation}`);
  await check(chat).toContainText(`Клиент №${fixture.client}`);
  await chat.click();
  const history = page.getByRole('region', {name: 'История сообщений', exact: true});
  await check(history).toHaveAttribute('id', `conversation-${fixture.conversation}`);
  await check(history.getByTestId(`message-${fixture.confirmation}`)).toContainText(fixture.confirmation_text);
  await check(history.getByTestId(`message-${fixture.reminder}`)).toContainText(fixture.reminder_text);
  const picker = history.getByLabel('Сохранённая заявка', {exact: true});
  await check(picker.locator('option')).toHaveCount(2);
  if (await picker.inputValue() !== fixture.request) await picker.selectOption(fixture.request);
  await checkWork(history.getByRole('region', {name: 'Работа клиента', exact: true}));
  console.log(JSON.stringify({
    profile, phase, viewport: page.viewportSize(), client: fixture.client, request: fixture.request,
    session: fixture.session, appointment: fixture.appointment, amount_minor: 50_000,
    receipt: fixture.receipt, receipt_status: fixture.receipt_status,
  }));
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
      const authReads = [];
      page.on('response', response => {
        const path = new URL(response.url()).pathname;
        if (path.startsWith('/api/v1/auth/')) authReads.push({path, status: response.status()});
      });
      await page.goto(fixture.origin);
      await page.getByLabel('Логин', {exact: true}).fill(fixture.login);
      await page.getByLabel('Пароль', {exact: true}).fill(fixture.password);
      await page.getByRole('button', {name: 'Войти', exact: true}).click();
      try {
        await check(page.getByText('ACTIVE SESSION', {exact: true})).toBeVisible();
      } catch (error) {
        console.log(JSON.stringify({profile, auth: authReads, alerts: await page.getByRole('alert').allTextContents()}));
        throw error;
      }
      expect(page.viewportSize()).toEqual(options.viewport);
      await checkBothPaths(page, profile, 'initial');
      await page.reload();
      await checkBothPaths(page, profile, 'reload');
    } finally {
      await context.close();
    }
  }
} finally {
  await browser.close();
}
