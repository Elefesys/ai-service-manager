import {createInterface} from 'node:readline';
import {chromium, expect} from '@playwright/test';

const stdin = createInterface({input: process.stdin, crlfDelay: Infinity});
const lines = stdin[Symbol.asyncIterator]();
const read = async () => JSON.parse((await lines.next()).value);
const emit = row => console.log(JSON.stringify(row));
const checkpoint = (name, result) => emit({checkpoint: name, result});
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
  const past = calendar.getByRole('region', {name: 'История календаря', exact: true});
  const work = calendar.getByRole('region', {name: 'Работа из календаря', exact: true});
  const booking = work.getByRole('region', {name: 'Запись сейчас', exact: true});
  const row = id => active.getByTestId(`calendar-entry-${id}`);

  async function open(id, reload = false) {
    if (reload) await page.reload();
    const workspace = page.getByLabel('Workspace', {exact: true});
    await check(workspace).toBeVisible();
    if (await workspace.inputValue() !== input.workspace) await workspace.selectOption(input.workspace);
    await page.getByRole('button', {name: new RegExp(input.business)}).click();
    await calendar.getByRole('button', {name: 'Открыть календарь', exact: true}).click();
    await calendar.getByLabel('Дата календаря', {exact: true}).fill(input.day);
    await row(id).getByRole('button', {name: 'Открыть работу', exact: true}).click();
  }

  async function checkView(phase, id, {block, moved = false, conflict = false, report = true} = {}) {
    const interval = moved ? '10:30–11:35' : '10:00–11:05';
    const busy = moved ? '10:20–11:40' : '09:50–11:10';
    const appointment = row(id);
    await check(active.getByRole('listitem')).toHaveCount(block ? 2 : 1);
    await check(appointment).toHaveAttribute('data-status', 'CONFIRMED');
    await check(appointment).toHaveAttribute('data-request-id', input.request_id);
    await check(appointment).toHaveAttribute('data-session-id', input.session_id);
    await check(appointment.getByText(/^Визит /)).toContainText(interval);
    await check(appointment.getByText(/^Занятость /)).toContainText(busy);
    await check(work.getByTestId('service-request-id')).toHaveText(input.request_id);
    await check(work.getByTestId('service-order-id')).toHaveText(input.order_id);
    await check(work.getByTestId('service-session-id')).toHaveText(input.session_id);
    await check(work).toContainText(`Клиент №${input.client_id}`);
    await check(booking).toHaveAttribute('data-booking-id', id);
    await check(booking).toHaveAttribute('data-booking-status', 'CONFIRMED');
    await check(booking).toHaveAttribute('data-session-id', input.session_id);
    await check(booking).toContainText(interval);
    const payment = booking.getByTestId('payment-obligation');
    await check(payment).toHaveAttribute('data-obligation-id', input.obligation);
    await check(payment).toHaveAttribute('data-payment-status', 'PAID');
    await check(payment).toContainText('Получено 500 ₽');
    if (block) {
      await check(row(block)).toHaveAttribute('data-status', 'BLOCKED');
      await check(row(block)).toContainText('11:15–11:30');
    }
    if (moved) {
      await check(row(input.original)).toHaveCount(0);
      const historical = past.getByTestId(`calendar-entry-${input.original}`);
      await check(historical).toHaveAttribute('data-status', 'CANCELLED');
      await check(historical).toContainText('Запись перенесена');
      await check(historical).toContainText('10:00–11:05');
    } else {
      await check(past.getByTestId(`calendar-entry-${input.original}`)).toHaveCount(0);
    }
    if (conflict) await check(booking.getByRole('alert')).toContainText('Блок 11:15–11:30');
    const viewport = page.viewportSize();
    if (report) emit({phase, ...viewport, id, interval, busy, block, conflict, moved, received_minor: 50_000});
  }

  async function post(path, click) {
    const [response] = await Promise.all([
      page.waitForResponse(item => new URL(item.url()).pathname === path && item.request().method() === 'POST'),
      click(),
    ]);
    return {
      status: response.status(), body: await response.json(),
      key: response.request().headers()['idempotency-key'], command: response.request().postDataJSON(),
    };
  }

  async function propose() {
    await booking.getByRole('button', {name: 'Перенести визит', exact: true}).click();
    await booking.getByLabel('Дата переноса', {exact: true}).fill(input.day);
    const issued = await post(`${input.move_path}-offers`, () =>
      booking.getByRole('button', {name: 'Подобрать время переноса', exact: true}).click());
    emit({phase: 'offer_response', status: issued.status, error: issued.body.error?.code,
      offer_id: issued.body.offer_id, option_count: issued.body.options?.length});
    expect(issued.status).toBe(200);
    expect(issued.body.timezone).toBe(input.timezone);
    const option = issued.body.options.find(item => Date.parse(item.visit_start) === Date.parse(input.new_start));
    expect(option).toBeDefined();
    await booking.getByLabel('Новое время', {exact: true}).selectOption(option.option_id);
    await booking.getByLabel('Причина переноса', {exact: true}).fill('Клиент попросил позже');
    return {offer_id: issued.body.offer_id, expires_at: issued.body.expires_at, option};
  }

  const submit = () => post(input.move_path, () =>
    booking.getByRole('button', {name: 'Подтвердить перенос', exact: true}).click());

  await page.goto(input.origin);
  await page.getByLabel('Логин', {exact: true}).fill(input.login);
  await page.getByLabel('Пароль', {exact: true}).fill(input.password);
  await page.getByRole('button', {name: 'Войти', exact: true}).click();
  await open(input.original);
  await checkView('original', input.original);
  const proposal = await propose();
  checkpoint('proposal', proposal);

  const blocked = await read();
  expect(blocked.phase).toBe('blocked');
  const declined = await submit();
  emit({phase: 'refusal_response', status: declined.status, error: declined.body.error});
  expect(declined.status).toBe(409);
  expect(declined.body).toEqual({error: {code: 'CALENDAR_CONFLICT', affected: [{kind: 'BLOCK', id: blocked.id}]}});
  for (const viewport of [desktop, narrow]) {
    await page.setViewportSize(viewport);
    await checkView('refused', input.original, {block: blocked.id, conflict: true});
  }
  for (const viewport of [desktop, narrow]) {
    await page.setViewportSize(viewport);
    await open(input.original, true);
    await checkView('refused_reload', input.original, {block: blocked.id});
  }
  checkpoint('blocked', declined);

  const move = await read();
  expect(move.phase).toBe('move');
  await page.setViewportSize(desktop);
  await open(input.original, true);
  await checkView('after_refusal_replay', input.original, {report: false});
  const fresh = await propose();
  expect(fresh.offer_id).not.toBe(proposal.offer_id);
  expect(fresh.option.option_id).not.toBe(proposal.option.option_id);
  const moved = await submit();
  emit({phase: 'move_response', status: moved.status, outcome: moved.body.outcome, error: moved.body.error});
  expect(moved.status).toBe(200);
  expect(moved.key).not.toBe(declined.key);
  expect(moved.body).toMatchObject({
    outcome: 'RESCHEDULED', session_id: input.session_id,
    booking: {outcome: 'CONFIRMED', previous_appointment_id: input.original, visit_start: input.new_start},
  });
  const next = moved.body.booking.appointment_id;
  for (const viewport of [desktop, narrow]) {
    await page.setViewportSize(viewport);
    await checkView('moved', next, {moved: true});
  }
  for (const viewport of [desktop, narrow]) {
    await page.setViewportSize(viewport);
    await open(next, true);
    await checkView('moved_reload', next, {moved: true});
  }
  checkpoint('move', {...moved, proposal: fresh});
} finally {
  stdin.close();
  process.stdin.pause();
  await browser.close();
}
