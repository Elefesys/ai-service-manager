import {createInterface} from 'node:readline';
import {chromium, devices, expect} from '@playwright/test';

const stdin = createInterface({input: process.stdin, crlfDelay: Infinity});
const commands = stdin[Symbol.asyncIterator]();
const {value: config} = await commands.next();
const input = JSON.parse(config);
const check = expect.configure({timeout: 10_000});

async function command(phase) {
  const {value, done} = await commands.next();
  if (done) throw new Error(`Missing test command ${phase}`);
  const data = JSON.parse(value);
  expect(data.phase).toBe(phase);
  return data;
}

async function chooseBusiness(page) {
  const workspace = page.getByLabel('Workspace', {exact: true});
  await check(workspace).toBeVisible();
  if (await workspace.inputValue() !== input.workspace) await workspace.selectOption(input.workspace);
  await page.getByRole('button', {name: new RegExp(input.business)}).click();
}

function reviewList(page) {
  const attention = page.getByRole('region', {name: 'Требует внимания', exact: true});
  return attention.getByRole('region', {name: 'Поступления на разбор', exact: true});
}

async function checkTask(reviews, overpaid) {
  await check(reviews.locator('[data-review-id]')).toHaveCount(1);
  const task = reviews.locator(`[data-review-id="${input.task}"]`);
  await check(task).toBeVisible();
  await check(task).toContainText(overpaid ? 'Получено 1 000 ₽' : 'Получено 500 ₽');
  await check(task.getByText('Переплата 500 ₽', {exact: true})).toHaveCount(overpaid ? 1 : 0);
  await check(task).toContainText('Срок удержания истёк.');
  return task;
}

async function refresh(page, reviews) {
  const [response] = await Promise.all([
    page.waitForResponse(result => new URL(result.url()).pathname.endsWith('/payment-reconciliation-reviews') &&
      result.request().method() === 'GET', {timeout: 10_000}),
    reviews.getByRole('button', {name: 'Обновить поступления', exact: true}).click(),
  ]);
  expect(response.status()).toBe(200);
}

async function checkWork(work, ids, status, bookingId) {
  await check(work).toContainText(`Клиент №${ids.client_id}`);
  await check(work.getByTestId('service-request-id')).toHaveText(ids.request_id);
  await check(work.getByTestId('service-order-id')).toHaveText(ids.order_id);
  await check(work.getByTestId('service-session-id')).toHaveText(ids.session_id);
  const booking = work.getByRole('region', {name: 'Запись сейчас', exact: true});
  await check(booking).toHaveAttribute('data-session-id', ids.session_id);
  await check(booking).toHaveAttribute('data-booking-id', bookingId);
  await check(booking).toHaveAttribute('data-booking-status', status);
  await check(booking.getByTestId('payment-obligation')).toHaveAttribute('data-obligation-id', ids.obligation);
  return booking;
}

async function checkA(page, movementIds) {
  const reviews = reviewList(page);
  const overpaid = movementIds.length === 2;
  const task = await checkTask(reviews, overpaid);
  await task.getByRole('button', {name: 'Открыть работу', exact: true}).click();
  const work = reviews.getByRole('region', {name: 'Работа из поступления', exact: true});
  const booking = await checkWork(work, input.a, 'EXPIRED', input.a.hold);
  const original = booking.getByRole('region', {name: 'Исходное удержание', exact: true});
  await check(original).toHaveAttribute('data-hold-id', input.a.hold);
  await check(original).toContainText('Визит по этому удержанию не подтверждён. Срок удержания истёк.');
  await check(original).toContainText('16:00–17:05');
  await check(booking.getByText('Срок исходного удержания').locator('time')).toHaveAttribute('datetime', input.a.deadline);
  const payment = booking.getByTestId('payment-obligation');
  await check(payment).toContainText(overpaid ? 'Получено 1 000 ₽' : 'Получено 500 ₽');
  if (overpaid) await check(payment).toContainText('Переплата 500 ₽');
  else await check(payment).not.toContainText('Переплата');
  await check(booking.getByTestId(/^payment-entry-/)).toHaveCount(movementIds.length);
  for (const id of movementIds) {
    const entry = booking.getByTestId(`payment-entry-${id}`);
    await check(entry).toContainText('ЮKassa');
    await check(entry).toContainText('500 ₽');
  }
  await check(booking.getByText('Запись подтверждена.', {exact: true})).toHaveCount(0);
  await work.getByRole('button', {name: 'Закрыть работу', exact: true}).click();
  return {task: input.task, hold: input.a.hold, order: input.a.order_id, movement_ids: movementIds,
    received_minor: overpaid ? 100000 : 50000, overpaid_minor: overpaid ? 50000 : 0};
}

async function checkB(page) {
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
  const work = calendar.getByRole('region', {name: 'Работа из календаря', exact: true});
  const booked = await checkWork(work, input.b, 'CONFIRMED', input.b.appointment);
  await check(booked.getByText('Запись подтверждена.', {exact: true})).toBeVisible();
  await check(booked.getByTestId('payment-obligation')).toContainText('Получено 500 ₽');
  return {appointment: input.b.appointment, b_client: input.b.client_id, b_order: input.b.order_id, visit: '16:00–17:05'};
}

const browser = await chromium.launch();
const pages = [];
try {
  let storageState;
  for (const options of [
    {viewport: {width: 1280, height: 720}},
    {...devices['Pixel 5'], viewport: {width: 393, height: 727}},
  ]) {
    const context = await browser.newContext({...options, storageState, locale: 'ru-RU', timezoneId: input.timezone});
    const page = await context.newPage();
    const mutations = [];
    const statuses = [];
    const root = `/api/v1/workspaces/${input.workspace}/businesses/${input.business}`;
    page.on('request', request => {
      const path = new URL(request.url()).pathname;
      if (path.startsWith(`${root}/`) && request.method() !== 'GET') mutations.push(path);
    });
    page.on('response', response => {
      const path = new URL(response.url()).pathname;
      const endpoint = ['payment-reconciliation-reviews', 'scheduling/conflicts', 'scheduling/day',
        'booking', 'payment-obligation', 'payment-activity'].find(name => path.endsWith(`/${name}`));
      if (endpoint) statuses.push({endpoint, status: response.status()});
    });
    await page.goto(input.origin);
    if (!storageState) {
      await page.getByLabel('Логин', {exact: true}).fill(input.login);
      await page.getByLabel('Пароль', {exact: true}).fill(input.password);
      await page.getByRole('button', {name: 'Войти', exact: true}).click();
      await check(page.getByLabel('Workspace', {exact: true})).toBeVisible();
      storageState = await context.storageState();
    }
    expect(page.viewportSize()).toEqual(options.viewport);
    pages.push({page, mutations, statuses});
  }

  async function phase(name, verify) {
    for (const {page, mutations, statuses} of pages) {
      try {
        const result = await verify(page);
        expect(mutations).toEqual([]);
        console.log(JSON.stringify({...page.viewportSize(), phase: name, ...result}));
      } catch (error) {
        console.log(JSON.stringify({...page.viewportSize(), phase: name, failed: true, statuses}));
        throw error;
      }
    }
    console.log(JSON.stringify({checkpoint: name}));
  }

  const first = [input.a.movement];
  await phase('initial', async page => {
    await chooseBusiness(page);
    return checkA(page, first);
  });
  await command('first_replayed');
  await phase('first_replayed', async page => {
    await refresh(page, reviewList(page));
    return checkA(page, first);
  });
  const {second_movement: second} = await command('refreshed');
  const both = [...first, second];
  await phase('refreshed', async page => {
    await checkTask(reviewList(page), false);
    await refresh(page, reviewList(page));
    return {...await checkA(page, both), ...await checkB(page)};
  });
  await command('reload');
  await phase('reload', async page => {
    await page.reload();
    await chooseBusiness(page);
    return {...await checkA(page, both), ...await checkB(page)};
  });
} finally {
  stdin.close();
  await browser.close();
}
