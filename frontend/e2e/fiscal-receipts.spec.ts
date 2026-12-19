import {execFile} from 'node:child_process';
import {randomUUID} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {promisify} from 'node:util';
import {expect, test} from '@playwright/test';
import type {Locator, Page} from '@playwright/test';
import type {Checkout, PaidHoldReview, PaymentActivity, PaymentReconciliationPage} from '../src/client-payments-api';
import type {FiscalHoldView} from '../src/fiscal-receipts-api';
import type {QuoteDelivery} from '../src/intake-api';
import type {OwnerDay} from '../src/owner-calendar-api';
import type {Availability, ScheduleCommand, SessionBookingView} from '../src/scheduling-api';

type Owner = {login: string; workspace_id: string; business_id: string; user_account_id: string};
type FixturePhase = 'seed' | 'price-first' | 'deliver-quote' | 'agree-quote' | 'booking-offer' | 'booking-select';
type Choice = {allocation_id: string} & (
  {outcome: 'HELD'; hold_id: string; expires_at: string} |
  {outcome: 'CONFIRMED'; hold_id: string; appointment_id: string}
);

function fixtureOwner() {
  const file = process.env.ASM_BROWSER_FIXTURE_FILE;
  const password = process.env.ASM_BROWSER_PASSWORD_FILE;
  if (!file || !password) throw new Error('E2E_FISCAL_PRIVATE_FIXTURES_REQUIRED');
  const fixture = JSON.parse(readFileSync(file, 'utf8')) as {calendar_base: string; messaging_fixtures: {knowledge: Owner}};
  return {owner: fixture.messaging_fixtures.knowledge, password: readFileSync(password, 'utf8'), calendarBase: fixture.calendar_base};
}

async function fixture<T>(role: 'browser-provision' | 'browser-runtime', action: string, args: string[] = []): Promise<T> {
  const envFile = process.env.ASM_BROWSER_ENV_FILE;
  if (!envFile) throw new Error('E2E_FISCAL_TEST_RUNTIME_REQUIRED');
  const script = role === 'browser-provision' ? 'm2_4_browser_fixture.py' : 'm2_4_browser_worker.py';
  const command = ['compose', '--env-file', envFile, '-f', 'compose.yaml', '-f', 'compose.browser.yaml', '--profile', 'browser',
    'run', '--no-deps', '--rm', '-T', '--user', `${process.getuid!()}:${process.getgid!()}`, role, 'python', `scripts/${script}`,
    '--preset', 'knowledge', '--action', action, ...args];
  try {
    const result = await promisify(execFile)('docker', command, {cwd: resolve(process.cwd(), '..'), timeout: 35000, maxBuffer: 16384});
    return JSON.parse(result.stdout);
  } catch (error) {
    const {stderr} = error as {stderr?: string};
    const diagnostic = stderr?.split(/\r?\n/).find(line => /^M2_4_BROWSER_DIAGNOSTIC:[a-z0-9;=_]+$/i.test(line));
    throw new Error(`E2E_FISCAL_FIXTURE_FAILED:${action}${diagnostic ? ` ${diagnostic}` : ''}`);
  }
}

async function chooseBusiness(page: Page, owner: Owner) {
  await expect(page.getByText('ACTIVE SESSION', {exact: true})).toBeVisible();
  const workspace = page.getByLabel('Workspace', {exact: true});
  if (await workspace.inputValue() !== owner.workspace_id) await workspace.selectOption(owner.workspace_id);
  await page.getByRole('button', {name: /Synthetic business/}).click();
}

async function publishService(page: Page, name: string, deposit: 'NONE' | 'FIXED_DEPOSIT' = 'FIXED_DEPOSIT') {
  const settings = page.getByRole('region', {name: 'Настройки бизнеса', exact: true});
  await expect(settings.getByRole('button', {name: 'Добавить услугу', exact: true})).toBeEnabled();
  if (await settings.getByLabel('Название услуги 1', {exact: true}).count() === 0) {
    await settings.getByRole('button', {name: 'Добавить услугу', exact: true}).click();
  }
  await settings.getByLabel('Название услуги 1', {exact: true}).fill(name);
  await settings.getByRole('textbox', {name: 'Описание услуги 1', exact: true}).fill('Synthetic receipt fixture');
  await settings.getByRole('button', {name: 'Применить шаблон новой татуировки v1', exact: true}).first().click();
  const rules = settings.getByRole('button', {name: /^Удалить правило \d+$/});
  for (let index = await rules.count() - 1; index >= 0; index--) await rules.nth(index).click();
  await settings.getByLabel('Режим цены 1', {exact: true}).selectOption('FIXED');
  await settings.getByLabel('Цена, копейки 1', {exact: true}).fill('400000');
  await settings.getByLabel('Режим длительности 1', {exact: true}).selectOption('FIXED');
  await settings.getByLabel('Длительность, минуты 1', {exact: true}).fill('65');
  await settings.getByRole('combobox', {name: 'Режим предоплаты 1', exact: true}).selectOption(deposit);
  await settings.getByLabel('Предоплата, копейки 1', {exact: true}).fill(deposit === 'FIXED_DEPOSIT' ? '50000' : '');
  await settings.getByRole('button', {name: 'Сохранить черновик', exact: true}).click();
  await expect(settings.getByText('Команда подтверждена. Текущее состояние получено.', {exact: true})).toBeVisible();
  await settings.getByRole('button', {name: 'Проверить и показать предпросмотр', exact: true}).click();
  const publish = settings.getByRole('button', {name: 'Опубликовать черновик', exact: true});
  await expect(publish).toBeEnabled();
  await publish.click();
  await expect(settings.getByRole('heading', {name: `${name} · Активна`, exact: true})).toBeVisible();
}

async function prepareVisit(page: Page, owner: Owner, calendarBase: string, variant: string, ahead: number, holdMinutes = 5) {
  const scope = [owner.workspace_id, owner.business_id, owner.user_account_id];
  async function intake<T>(phase: FixturePhase, args: string[] = []) {
    return fixture<T>('browser-runtime', 'fiscal-intake', ['--fiscal-variant', variant,
      '--fiscal-phase', phase, '--fiscal-scope', ...scope, ...args]);
  }
  const {conversation_id: conversation} = await intake<{conversation_id: string}>('seed');
  const inbox = page.getByRole('region', {name: 'Переписка', exact: true});
  await inbox.getByRole('button', {name: 'Обновить диалоги', exact: true}).click();
  await page.getByTestId(`conversation-${conversation}`).click();
  const control = page.getByRole('region', {name: 'Управление диалогом', exact: true});
  await control.getByRole('button', {name: 'Разрешить автоматику', exact: true}).click();
  await expect(control.getByText('Автоматика разрешена', {exact: true})).toBeVisible();
  const conversationRef = ['--fiscal-conversation', conversation];
  const {message_id: message} = await intake<{message_id: string}>('price-first', conversationRef);
  const panel = page.getByRole('region', {name: 'Предварительный запрос', exact: true});
  await inbox.getByRole('button', {name: 'Обновить сообщения', exact: true}).click();
  await panel.getByRole('button', {name: 'Обновить сводку', exact: true}).click();
  const fields = panel.getByRole('group', {name: 'Выбор сведений для заявки'});
  await fields.getByLabel('Начало работы', {exact: true}).selectOption(message);
  for (const label of ['Идея: flower', 'Место: forearm', 'Примерный размер: 20 mm', 'Стиль: linework',
    'Начало и выбранные сведения относятся к одной работе']) {
    await fields.getByRole('checkbox', {name: label, exact: true}).check();
  }
  await fields.getByRole('button', {name: 'Создать заявку', exact: true}).click();
  const work = panel.getByRole('region', {name: 'Черновик заявки', exact: true});
  const request = work.getByTestId('service-request-id');
  await expect(request).toHaveText(/^[0-9a-f-]{36}$/);
  const requestId = (await request.textContent())!;
  const reference = [...conversationRef, '--fiscal-request', requestId];
  const business = `/api/v1/workspaces/${owner.workspace_id}/businesses/${owner.business_id}`;
  const workPath = `${business}/intake/conversations/${conversation}/service-requests/${requestId}`;
  await work.getByRole('button', {name: /^(Оценить заявку|Пересчитать оценку)$/}).click();
  await expect(work.getByRole('region', {name: 'Оценка заявки', exact: true}).getByText('Выполнимо', {exact: true})).toBeVisible();
  await work.getByRole('button', {name: /^(Рассчитать|Пересчитать) цену$/}).click();
  const proposal = work.getByRole('region', {name: 'Предложение клиенту', exact: true});
  await expect(proposal.getByRole('status')).toHaveText('Предложение в очереди на отправку');
  expect(await intake('deliver-quote', reference)).toMatchObject({status: 'SENT', effects: 1});
  await intake('agree-quote', reference);
  const quoteResponse = await page.request.get(`${workPath}/quote`);
  expect(quoteResponse.status()).toBe(200);
  const {agreement, quote} = await quoteResponse.json() as QuoteDelivery;
  if (!agreement || !quote) throw new Error('E2E_FISCAL_AGREED_QUOTE_REQUIRED');

  const refs = new URLSearchParams({client_id: quote.material.client_id, quote_id: quote.quote_id, order_id: agreement.order_id});
  const session = `${workPath}/sessions/${agreement.session_id}`;
  const availability = `${session}/availability?${refs}`;
  const {csrf_token: csrf} = await (await page.request.get('/api/v1/auth/session')).json() as {csrf_token: string};
  const headers = {'X-CSRF-Token': csrf, Origin: new URL(page.url()).origin};
  async function configure(data: ScheduleCommand) {
    const response = await page.request.post(availability, {data, headers});
    expect(response.status()).toBe(200);
    return await response.json() as Availability;
  }
  const initial = await (await page.request.get(availability)).json() as Availability;
  const schedule = initial.timezone === null ? await configure({action: 'schedule', expected_version: initial.schedule_version,
    timezone: 'Asia/Novosibirsk', week: Array.from({length: 7}, (_, weekday) => ({weekday, start_minute: 570, end_minute: 1080}))}) : initial;
  const policy = await configure({action: 'policy', expected_version: schedule.schedule_version, step_minutes: 15,
    buffer_before_minutes: 10, buffer_after_minutes: 5, minimum_notice_minutes: 60, horizon_days: 31, offer_ttl_minutes: 10, hold_ttl_minutes: holdMinutes});
  const target = new Date(`${calendarBase}T00:00:00Z`);
  target.setUTCDate(target.getUTCDate() + ahead);
  const day = target.toISOString().slice(0, 10);
  await configure({action: 'exception', expected_version: policy.schedule_version, date: day, windows: [{start_minute: 945, end_minute: 1080}]});
  async function choose() {
    const offered = await intake<{options: {option_id: string; visit_start: string}[]}>('booking-offer', [...reference, '--fiscal-day', day]);
    const option = offered.options.find(candidate => Date.parse(candidate.visit_start) === Date.parse(`${day}T16:00:00+07:00`));
    if (!option) throw new Error('E2E_FISCAL_VISIT_SLOT_REQUIRED');
    const since = new Date().toISOString();
    const choice = await intake<Choice>('booking-select', [...reference, '--fiscal-option', option.option_id]);
    return {choice, since};
  }
  return {conversation, session, refs, day, scope, choose, requestId, sessionId: agreement.session_id};
}

test('@narrow M8.3 shows linked test receipt duties and keeps the original payment and visit', async ({page}, info) => {
  test.setTimeout(180000);
  page.setDefaultTimeout(12000);
  const narrow = info.project.name === 'chromium-narrow';
  const variant = narrow ? 'fiscal-narrow' : 'fiscal-desktop';
  const {owner, password, calendarBase} = fixtureOwner();
  await page.goto('/');
  await page.getByLabel('Логин', {exact: true}).fill(owner.login);
  await page.getByLabel('Пароль', {exact: true}).fill(password);
  await page.getByRole('button', {name: 'Войти', exact: true}).click();
  await chooseBusiness(page, owner);
  await publishService(page, `Synthetic intake consultation ${variant} ${randomUUID()}`);
  const {session, refs, day, scope, choose} = await prepareVisit(page, owner, calendarBase, variant, narrow ? 27 : 26);
  const {choice: hold} = await choose();
  if (hold.outcome !== 'HELD') throw new Error('E2E_FISCAL_HOLD_REQUIRED');
  await fixture('browser-provision', 'fiscal-profile', []);
  const project = () => fixture('browser-runtime', 'fiscal-project', []);
  const holdRefs = `${refs}&hold_id=${hold.hold_id}`;
  const calendar = page.getByRole('region', {name: 'Календарь мастера', exact: true});
  const calendarCard = calendar.getByRole('region', {name: 'Работа из календаря', exact: true});
  const queue = page.getByRole('region', {name: 'Чеки в Action Center', exact: true});
  const queueCard = queue.getByRole('region', {name: 'Карточка чека из Action Center', exact: true});
  const fiscalRow = (card: Locator, id: string) => card.getByTestId(`fiscal-receipt-${id}`);

  async function openWork(bookingId: string) {
    await calendar.getByRole('button', {name: 'Открыть календарь', exact: true}).click();
    await calendar.getByLabel('Дата календаря', {exact: true}).fill(day);
    await calendar.getByTestId(`calendar-entry-${bookingId}`).getByRole('button', {name: 'Открыть работу', exact: true}).click();
  }

  async function submit(locator: Locator, path: string, name: string) {
    const response = page.waitForResponse(item => new URL(item.url()).pathname === `${session}/${path}` && item.request().method() === 'POST');
    await locator.getByRole('button', {name, exact: true}).click();
    const saved = await response;
    expect(saved.status()).toBe(200);
    return (await saved.json() as {id: string}).id;
  }

  async function readReceipts() {
    const response = await page.request.get(`${session}/fiscal-receipts?${holdRefs}`);
    expect(response.status()).toBe(200);
    const state = await response.json() as FiscalHoldView;
    expect(state.live_ready).toBe(false);
    return state.items;
  }

  async function snapshot(card: Locator, label: string) {
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
    const name = `m8-3-${label}-${info.project.name}.png`;
    const path = process.env.ASM_BROWSER_REPORT_DIR ? resolve(process.env.ASM_BROWSER_REPORT_DIR, name) : info.outputPath(name);
    await card.getByRole('region', {name: 'Запись сейчас', exact: true}).screenshot({path});
    await info.attach(name, {path, contentType: 'image/png'});
  }

  async function confirmProof(id: string, stage: 'registration' | 'delivery') {
    const row = fiscalRow(queueCard, id);
    const registering = stage === 'registration';
    await row.getByRole('button', {name: registering ? 'Зарегистрировать чек' : 'Отметить передачу', exact: true}).click();
    const {evidence_token: proof} = await fixture<{evidence_token: string}>('browser-provision', 'fiscal-evidence', [
      '--fiscal-receipt', id, '--fiscal-evidence', stage,
    ]);
    const input = row.getByLabel('Идентификатор тестового доказательства');
    await expect(input).toHaveAttribute('type', 'password');
    try { await input.fill(proof); }
    catch { throw new Error('E2E_FISCAL_EVIDENCE_ENTRY_FAILED'); }
    const saved = await submit(row, `fiscal-receipts/${id}`, registering ? 'Подтвердить регистрацию' : 'Подтвердить передачу');
    expect(saved).toBe(id);
  }

  await openWork(hold.hold_id);
  const cash = calendarCard.getByRole('region', {name: 'Поступления и возвраты', exact: true});
  await cash.getByRole('button', {name: 'Отметить оплату', exact: true}).click();
  await cash.getByLabel('Сумма, ₽', {exact: true}).fill('500');
  await cash.getByLabel('Основание', {exact: true}).fill('Наличные перед визитом');
  const risk = cash.getByRole('checkbox', {name: 'Подтверждаю риск двойного получения', exact: true});
  if (await risk.count() > 0) await risk.check();
  const since = new Date().toISOString();
  const cashId = await submit(cash, 'payment-receipts', 'Сохранить оплату');
  const applied = await fixture('browser-runtime', 'manual-payment-apply', ['--checkout-scope', ...scope,
    '--checkout-since', since, '--checkout-payment', cashId]);
  expect(applied).toMatchObject({verification_get: 0, provider_post: 0, delivered: 1});
  await project();
  const booking = (await (await page.request.get(`${session}/booking?${refs}`)).json() as SessionBookingView).booking;
  if (booking?.outcome !== 'CONFIRMED') throw new Error('E2E_FISCAL_CONFIRMED_VISIT_REQUIRED');
  expect(booking).toMatchObject({hold_id: hold.hold_id, allocation_id: hold.allocation_id});
  const initial = await readReceipts();
  expect(initial).toEqual([expect.objectContaining({kind: 'PREPAYMENT', status: 'REQUIRED', amount_minor: 50000,
    source_movement_id: cashId, responsible_id: owner.user_account_id, due_at: expect.any(String), requires_delivery: true})]);
  const prepayment = initial[0];

  await queue.getByRole('button', {name: 'Обновить задачи по чекам', exact: true}).click();
  const task = queue.getByTestId(`fiscal-task-${prepayment.id}`);
  await expect(task).toHaveCount(1);
  await task.getByRole('button', {name: 'Открыть карточку чека', exact: true}).click();
  await expect(queueCard.getByTestId('payment-obligation')).toContainText('Получено 500 ₽');
  const advance = fiscalRow(queueCard, prepayment.id);
  await expect(advance).toContainText('Тестовый чек на предоплату 500 ₽ — требуется');
  await expect(advance).toContainText(owner.user_account_id);
  await expect(advance.locator('time')).toHaveAttribute('datetime', prepayment.due_at!);
  await snapshot(queueCard, 'required');

  await advance.getByRole('button', {name: 'Начать оформление', exact: true}).click();
  expect(await submit(advance, `fiscal-receipts/${prepayment.id}`, 'Подтвердить начало')).toBe(prepayment.id);
  await expect(advance).toHaveAttribute('data-fiscal-status', 'WAITING');
  await confirmProof(prepayment.id, 'registration');
  await expect(advance).toContainText('зарегистрирован, ждём передачи');
  await expect(advance.getByText('Автор регистрации', {exact: true})).toBeVisible();
  await expect(advance.getByText('Автор передачи', {exact: true})).toHaveCount(0);
  await confirmProof(prepayment.id, 'delivery');
  await expect(advance).toHaveAttribute('data-fiscal-status', 'DELIVERED');
  await expect(task).toHaveCount(0);

  await page.reload();
  await chooseBusiness(page, owner);
  await openWork(booking.appointment_id);
  const persisted = fiscalRow(calendarCard, prepayment.id);
  await expect(persisted).toHaveAttribute('data-fiscal-status', 'DELIVERED');
  await expect(persisted.getByText('Автор передачи', {exact: true})).toBeVisible();
  await expect(persisted.locator('time')).toHaveCount(3);

  const payment = calendarCard.getByTestId(`payment-entry-${cashId}`);
  const activity = calendarCard.getByRole('region', {name: 'Поступления и возвраты', exact: true});
  await payment.getByRole('button', {name: 'Вернуть деньги', exact: true}).click();
  await activity.getByLabel('Сумма, ₽', {exact: true}).fill('300');
  await activity.getByLabel('Основание', {exact: true}).fill('Наличные выданы клиенту');
  await activity.getByRole('checkbox', {name: 'Подтверждаю выдачу наличных клиенту', exact: true}).check();
  const refundId = await submit(activity, 'payment-refunds', 'Подтвердить возврат');
  await project();
  const returned = (await readReceipts()).find(item => item.kind === 'REFUND');
  expect(returned).toMatchObject({status: 'REQUIRED', amount_minor: 30000, source_movement_id: refundId,
    related_movement_id: cashId, related_receipt_id: prepayment.id});
  if (!returned) throw new Error('E2E_FISCAL_REFUND_RECEIPT_REQUIRED');
  await fixture('browser-provision', 'fiscal-overdue', ['--fiscal-receipt', returned.id]);
  await queue.getByRole('button', {name: 'Обновить задачи по чекам', exact: true}).click();
  const refundTask = queue.getByTestId(`fiscal-task-${returned.id}`);
  await expect(refundTask).toHaveCount(1);
  await expect(refundTask).toContainText('срок истёк');
  await refundTask.getByRole('button', {name: 'Открыть карточку чека', exact: true}).click();
  const refundRow = fiscalRow(queueCard, returned.id);
  await refundRow.getByRole('button', {name: 'Отметить ошибку', exact: true}).click();
  expect(await submit(refundRow, `fiscal-receipts/${returned.id}`, 'Сохранить ошибку')).toBe(returned.id);
  await expect(refundRow).toContainText('Тестовый чек на возврат 300 ₽ — ошибка · срок истёк');
  await expect(refundTask).toHaveCount(1);
  await expect(queueCard.getByTestId('payment-obligation')).toContainText('Возвращено 300 ₽');
  await expect(queueCard.getByText('200 ₽', {exact: true})).toBeVisible();
  await expect(queueCard.getByText('Запись подтверждена.', {exact: true})).toBeVisible();
  expect((await (await page.request.get(`${session}/booking?${refs}`)).json() as SessionBookingView).booking).toEqual(booking);
  await snapshot(queueCard, 'returned');

  const final = await readReceipts();
  expect(final.map(item => [item.id, item.amount_minor, item.status]).sort()).toEqual([
    [prepayment.id, 50000, 'DELIVERED'], [returned.id, 30000, 'FAILED'],
  ].sort());
  console.log('M8.3 Chromium', JSON.stringify({viewport: info.project.name, hold: hold.hold_id,
    appointment: booking.appointment_id, allocation: booking.allocation_id, cash: cashId, refund: refundId,
    prepayment_receipt: prepayment.id, refund_receipt: returned.id, received_minor: 50000, refunded_minor: 30000,
    available_minor: 20000, profile_live_ready: false, ...applied as object}));
});

test('@narrow M8.4A opens the original late-payment work from Action Center', async ({page}, info) => {
  test.setTimeout(210000);
  page.setDefaultTimeout(12000);
  const narrow = info.project.name === 'chromium-narrow';
  const variant = narrow ? 'late-narrow' : 'late-desktop';
  const ahead = narrow ? 29 : 28;
  const {owner, password, calendarBase} = fixtureOwner();
  const root = `/api/v1/workspaces/${owner.workspace_id}/businesses/${owner.business_id}`;

  await page.goto('/');
  await page.getByLabel('Логин', {exact: true}).fill(owner.login);
  await page.getByLabel('Пароль', {exact: true}).fill(password);
  await page.getByRole('button', {name: 'Войти', exact: true}).click();
  await chooseBusiness(page, owner);
  await publishService(page, `Synthetic intake consultation ${variant}-a ${randomUUID()}`);
  const a = await prepareVisit(page, owner, calendarBase, `${variant}-a`, ahead, 1);
  await fixture('browser-runtime', 'checkout-register', ['--checkout-scope', ...a.scope]);
  const {choice: hold, since} = await a.choose();
  if (hold.outcome !== 'HELD') throw new Error('Expected the original prepayment hold');
  const deadline = hold.expires_at;
  const checkout = await fixture<{payment_id: string}>('browser-runtime', 'checkout-deliver', [
    '--checkout-scope', ...a.scope, '--checkout-since', since,
  ]);
  expect(checkout).toMatchObject({provider_post: 1, delivered: 1});

  await publishService(page, `Synthetic intake consultation ${variant}-b ${randomUUID()}`, 'NONE');
  const b = await prepareVisit(page, owner, calendarBase, `${variant}-b`, ahead);
  expect(b.day).toBe(a.day);
  expect(b.refs.get('client_id')).not.toBe(a.refs.get('client_id'));

  async function get<T>(path: string): Promise<T> {
    const response = await page.request.get(path);
    expect(response.status(), path).toBe(200);
    return await response.json() as T;
  }
  const currentA = () => get<SessionBookingView>(`${a.session}/booking?${a.refs}`);
  await expect.poll(async () => (await currentA()).booking?.outcome, {timeout: 65000}).toBe('EXPIRED');
  const {choice: booked} = await b.choose();
  if (booked.outcome !== 'CONFIRMED') throw new Error('Expected client B to take 16:00');
  const currentB = () => get<SessionBookingView>(`${b.session}/booking?${b.refs}`);
  const visitB = await currentB();
  expect(visitB.booking).toMatchObject({outcome: 'CONFIRMED', appointment_id: booked.appointment_id,
    allocation_id: booked.allocation_id, visit_start: `${b.day}T16:00:00+07:00`});
  expect(visitB.requires_prepayment).toBeUndefined();

  const providerArgs = ['--checkout-scope', ...a.scope, '--checkout-payment', checkout.payment_id];
  const applied = await fixture('browser-runtime', 'checkout-late', providerArgs);
  expect(applied).toEqual({verification_get: 1, provider_post: 0, delivered: 0});
  const readTask = async () => {
    const queue = await get<PaymentReconciliationPage>(`${root}/payment-reconciliation-reviews`);
    const matches = queue.items.filter((task): task is PaidHoldReview =>
      task.reason === 'PAID_HOLD_NOT_CONFIRMED' && task.hold_id === hold.hold_id);
    expect(matches).toEqual([expect.objectContaining({reason: 'PAID_HOLD_NOT_CONFIRMED',
      booking_issue: 'HOLD_EXPIRED', amount_minor: 50000, overpaid_minor: 0})]);
    return matches[0];
  };
  const activityPath = `${a.session}/payment-activity?${a.refs}&hold_id=${hold.hold_id}`;
  const activity = await get<PaymentActivity>(activityPath);
  expect(activity.entries).toEqual([expect.objectContaining({kind: 'PAYMENT', source: 'YOOKASSA', amount_minor: 50000})]);
  const task = await readTask();
  const calendarPath = `${root}/scheduling/day?date=${b.day}`;
  const calendarBefore = await get<OwnerDay>(calendarPath);
  expect(calendarBefore.entries).toEqual([expect.objectContaining({kind: 'APPOINTMENT',
    selection: expect.objectContaining({client_id: b.refs.get('client_id'), order_id: b.refs.get('order_id'), session_id: b.sessionId}),
    booking: expect.objectContaining({appointment_id: booked.appointment_id, allocation_id: booked.allocation_id}),
  })]);

  const writes: string[] = [];
  page.on('request', request => {
    const path = new URL(request.url()).pathname;
    if (path.startsWith(root) && request.method() !== 'GET') writes.push(path);
  });
  const reviews = page.getByRole('region', {name: 'Поступления на разбор', exact: true});
  const card = reviews.getByRole('region', {name: 'Работа из поступления', exact: true});
  const booking = card.getByRole('region', {name: 'Запись сейчас', exact: true});
  async function openA() {
    const row = reviews.locator(`[data-review-id="${task.id}"]`);
    await expect(row).toContainText('Получено 500 ₽');
    await row.getByRole('button', {name: 'Открыть работу', exact: true}).click();
    await expect(card).toContainText(`Клиент №${a.refs.get('client_id')}`);
    await expect(card.getByTestId('service-request-id')).toHaveText(a.requestId);
    await expect(card.getByTestId('service-order-id')).toHaveText(a.refs.get('order_id')!);
    await expect(booking).toHaveAttribute('data-session-id', a.sessionId);
    const original = booking.getByRole('region', {name: 'Исходное удержание', exact: true});
    await expect(original).toHaveAttribute('data-hold-id', hold.hold_id);
    await expect(original).toContainText('Визит по этому удержанию не подтверждён. Срок удержания истёк.');
    await expect(original).toContainText('16:00–17:05');
    await expect(booking.getByText('Срок исходного удержания').locator('time')).toHaveAttribute('datetime', deadline);
    await expect(booking.getByTestId('payment-obligation')).toContainText('Получено 500 ₽');
    await expect(booking.getByTestId(`payment-entry-${activity.entries[0].id}`)).toContainText('ЮKassa');
    await expect(booking.getByText('Запись подтверждена.', {exact: true})).toHaveCount(0);
  }

  await reviews.getByRole('button', {name: 'Обновить поступления', exact: true}).click();
  await openA();
  const replay = await fixture('browser-runtime', 'checkout-reconcile-repeat', providerArgs);
  expect(replay).toEqual({verification_get: 0, provider_post: 0, delivered: 0});
  await page.reload();
  await chooseBusiness(page, owner);
  await openA();

  async function screenshot(locator: Locator, label: string) {
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
    const name = `m8-4a-${label}-${info.project.name}.png`;
    const path = process.env.ASM_BROWSER_REPORT_DIR ? resolve(process.env.ASM_BROWSER_REPORT_DIR, name) : info.outputPath(name);
    await locator.screenshot({path});
    await info.attach(name, {path, contentType: 'image/png'});
  }
  await screenshot(booking, 'late-payment');
  const calendar = page.getByRole('region', {name: 'Календарь мастера', exact: true});
  await calendar.getByRole('button', {name: 'Открыть календарь', exact: true}).click();
  await calendar.getByLabel('Дата календаря', {exact: true}).fill(b.day);
  const entryB = calendar.getByTestId(`calendar-entry-${booked.appointment_id}`);
  await expect(entryB).toContainText('Визит 16:00–17:05');
  await entryB.getByRole('button', {name: 'Открыть работу', exact: true}).click();
  const cardB = calendar.getByRole('region', {name: 'Работа из календаря', exact: true});
  await expect(cardB).toContainText(`Клиент №${b.refs.get('client_id')}`);
  await expect(cardB.getByTestId('service-order-id')).toHaveText(b.refs.get('order_id')!);
  await expect(cardB.getByText('Запись подтверждена.', {exact: true})).toBeVisible();
  await expect(cardB.getByTestId('payment-obligation')).toHaveCount(0);
  await screenshot(entryB, 'appointment-b');

  expect(await readTask()).toEqual(task);
  expect(await currentA()).toMatchObject({booking: {outcome: 'EXPIRED', hold_id: hold.hold_id, allocation_id: hold.allocation_id}, history: []});
  expect(await currentB()).toEqual(visitB);
  expect(await get<PaymentActivity>(activityPath)).toEqual(activity);
  expect((await get<OwnerDay>(calendarPath)).entries).toEqual(calendarBefore.entries);
  expect(writes).toEqual([]);
  console.log('M8.4A Chromium', JSON.stringify({viewport: info.project.name, ...await page.viewportSize(),
    task: task.id, a: {client: a.refs.get('client_id'), order: a.refs.get('order_id'), session: a.sessionId, ...hold,
      received_minor: task.amount_minor, issue: task.booking_issue, confirmations: 0},
    b: {client: b.refs.get('client_id'), order: b.refs.get('order_id'), session: b.sessionId, ...booked},
    source: activity.entries[0].source, read_writes: writes.length, applied, replay}));
});

test('@narrow M8.4A-R1 opens the overpayment and the uncertain refund in one click', async ({page}, info) => {
  test.setTimeout(240000);
  page.setDefaultTimeout(12000);
  const narrow = info.project.name === 'chromium-narrow';
  const variant = narrow ? 'narrow' : 'desktop';
  const {owner, password, calendarBase} = fixtureOwner();
  const root = `/api/v1/workspaces/${owner.workspace_id}/businesses/${owner.business_id}`;

  await page.goto('/');
  await page.getByLabel('Логин', {exact: true}).fill(owner.login);
  await page.getByLabel('Пароль', {exact: true}).fill(password);
  await page.getByRole('button', {name: 'Войти', exact: true}).click();
  await chooseBusiness(page, owner);
  await fixture('browser-provision', 'fiscal-profile');

  async function get<T>(path: string): Promise<T> {
    const response = await page.request.get(path);
    expect(response.status(), path).toBe(200);
    return await response.json() as T;
  }
  const {csrf_token: csrf} = await get<{csrf_token: string}>('/api/v1/auth/session');
  const origin = new URL(page.url()).origin;
  const command = (key = randomUUID()) => ({'X-CSRF-Token': csrf, 'Idempotency-Key': key, Origin: origin});
  const review = page.getByRole('region', {name: 'Поступления на разбор', exact: true});
  const card = review.getByRole('region', {name: 'Работа из поступления', exact: true});
  const refresh = () => review.getByRole('button', {name: 'Обновить поступления', exact: true}).click();
  const row = (id: string) => review.locator(`[data-review-id="${id}"]`);
  const project = () => fixture('browser-runtime', 'fiscal-project');
  const readQueue = () => get<{items: {id: string; reason: string; amount_minor: number; overpaid_minor?: number;
    scope?: Record<string, string>}[]}>(`${root}/payment-reconciliation-reviews`);

  async function paidWork(kind: string, ahead: number) {
    await publishService(page, `Synthetic intake consultation ${kind}-${variant} ${randomUUID()}`);
    const work = await prepareVisit(page, owner, calendarBase, `${kind}-${variant}`, ahead);
    const shop = ['--checkout-scope', ...work.scope];
    await fixture('browser-runtime', 'checkout-register', shop);
    const {choice: hold, since} = await work.choose();
    if (hold.outcome !== 'HELD') throw new Error('Expected the original prepayment hold');
    const {payment_id: payment} = await fixture<{payment_id: string}>('browser-runtime', 'checkout-deliver',
      [...shop, '--checkout-since', since]);
    const holdRefs = `${work.refs}&hold_id=${hold.hold_id}`;
    const {checkout} = await get<{checkout: Checkout | null}>(`${work.session}/payment-checkout?${holdRefs}`);
    if (!checkout) throw new Error('Expected a stored checkout attempt');
    const paymentArgs = [...shop, '--checkout-payment', payment];
    const applied = await fixture('browser-runtime', 'checkout-confirm', paymentArgs);
    expect(applied).toEqual({verification_get: 1, provider_post: 0, delivered: 1});
    const booking = () => get<SessionBookingView>(`${work.session}/booking?${work.refs}`);
    const {booking: visit} = await booking();
    if (visit?.outcome !== 'CONFIRMED') throw new Error('Expected one confirmed visit');
    expect(visit).toMatchObject({hold_id: hold.hold_id, allocation_id: hold.allocation_id,
      visit_start: `${work.day}T16:00:00+07:00`});
    const activity = () => get<PaymentActivity>(`${work.session}/payment-activity?${holdRefs}`);
    const selection = {...Object.fromEntries(work.refs), hold_id: hold.hold_id};
    const expectedScope = {...selection, workspace_id: owner.workspace_id, business_id: owner.business_id,
      conversation_id: work.conversation, request_id: work.requestId, session_id: work.sessionId,
      allocation_id: hold.allocation_id};
    const calendar = async () => (await get<OwnerDay>(`${root}/scheduling/day?date=${work.day}`)).entries;
    expect(await calendar()).toEqual([expect.objectContaining({kind: 'APPOINTMENT',
      booking: expect.objectContaining({appointment_id: visit.appointment_id, allocation_id: visit.allocation_id})})]);
    expect((await readQueue()).items.filter(item => item.scope?.hold_id === hold.hold_id)).toEqual([]);
    return {work, hold, shop, payment, checkout, paymentArgs, applied, holdRefs, selection, expectedScope,
      visit, booking, activity, calendar};
  }

  async function deliverAdvances(paid: Awaited<ReturnType<typeof paidWork>>, expected: number) {
    await project();
    const path = `${paid.work.session}/fiscal-receipts?${paid.holdRefs}`;
    const receipts = await get<FiscalHoldView>(path);
    expect(receipts.items).toHaveLength(expected);
    for (const receipt of receipts.items) {
      expect(receipt).toMatchObject({kind: 'PREPAYMENT', status: 'REQUIRED', amount_minor: 50000, requires_delivery: true});
      for (const [action, stage] of [['REGISTER', 'registration'], ['DELIVER', 'delivery']]) {
        const {evidence_token} = await fixture<{evidence_token: string}>('browser-provision', 'fiscal-evidence',
          ['--fiscal-receipt', receipt.id, '--fiscal-evidence', stage]);
        const response = await page.request.post(`${paid.work.session}/fiscal-receipts/${receipt.id}`, {
          headers: command(), data: {...paid.selection, action, evidence_token},
        });
        expect(response.status()).toBe(200);
      }
    }
    const delivered = (await get<FiscalHoldView>(path)).items;
    expect(delivered.map(item => item.status)).toEqual(Array(expected).fill('DELIVERED'));
    const open = await get<{items: {id: string}[]}>(`${root}/fiscal-receipt-tasks`);
    expect(open.items.filter(item => delivered.some(receipt => item.id === receipt.id))).toEqual([]);
    return delivered.map(item => item.id);
  }

  const overpaid = await paidWork('overpayment', narrow ? 21 : 20);
  const secondId = randomUUID();
  const secondArgs = [...overpaid.shop, '--checkout-payment', secondId];
  const second = await fixture('browser-runtime', 'checkout-overpayment',
    [...secondArgs, '--checkout-attempt', overpaid.checkout.id]);
  expect(second).toEqual({verification_get: 1, provider_post: 0, delivered: 0});
  const overpaymentReceipts = await deliverAdvances(overpaid, 2);
  const overpaymentEntries = (await overpaid.activity()).entries;
  expect(overpaymentEntries).toEqual(Array(2).fill(expect.objectContaining({kind: 'PAYMENT', source: 'YOOKASSA', amount_minor: 50000})));
  const [excess] = (await readQueue()).items.filter(item => item.scope?.hold_id === overpaid.hold.hold_id);
  expect(excess).toMatchObject({reason: 'OVERPAYMENT', amount_minor: 100000, overpaid_minor: 50000,
    scope: overpaid.expectedScope});

  const returned = await paidWork('refund-review', narrow ? 23 : 22);
  const [receipt] = (await returned.activity()).entries;
  const refundReceipts = await deliverAdvances(returned, 1);
  const refundCommand = `${returned.work.session}/payment-refunds`;
  const refundData = {...returned.selection, payment_id: receipt.id, amount_minor: 30000,
    reason: 'Решение владельца', confirm_offline: false};
  const refundKey = randomUUID();
  const requested = await page.request.post(refundCommand, {headers: command(refundKey), data: refundData});
  expect(requested.status()).toBe(200);
  const {id: intent} = await requested.json() as {id: string};
  const refundArgs = [...returned.paymentArgs, '--refund-intent', intent];
  const lost = await fixture<{provider_refund: string}>('browser-runtime', 'refund-review-loss', refundArgs);
  expect(lost).toMatchObject({provider_post: 1, verification_get: 0, unavailable: 1, delivered: 0});
  const unknown = (await readQueue()).items.filter(item => item.scope?.hold_id === returned.hold.hold_id);
  expect(unknown).toEqual([expect.objectContaining({id: intent, reason: 'REFUND_UNKNOWN', amount_minor: 30000,
    scope: returned.expectedScope})]);

  const writes: string[] = [];
  page.on('request', request => {
    const path = new URL(request.url()).pathname;
    if (path.startsWith(root) && request.method() !== 'GET') writes.push(path);
  });
  const summary = card.getByTestId('payment-obligation');
  const refundRow = card.getByTestId(`payment-entry-${intent}`);
  async function verifyCard(paid: typeof overpaid) {
    await expect(card).toContainText(`Клиент №${paid.work.refs.get('client_id')}`);
    await expect(card.getByTestId('service-request-id')).toHaveText(paid.work.requestId);
    await expect(card.getByTestId('service-order-id')).toHaveText(paid.work.refs.get('order_id')!);
    await expect(card.getByRole('region', {name: 'Запись сейчас', exact: true})).toHaveAttribute('data-session-id', paid.work.sessionId);
    await expect(card.getByText('Запись подтверждена.', {exact: true})).toBeVisible();
    await expect(card.getByText('Срок исходного удержания').locator('time')).toHaveAttribute('datetime', paid.hold.expires_at);
  }
  async function openExcess() {
    await expect(row(excess.id)).toContainText('Переплата 500 ₽');
    await row(excess.id).getByRole('button', {name: 'Открыть переплату', exact: true}).click();
    await verifyCard(overpaid);
    await expect(summary).toContainText('Получено 1 000 ₽ · Переплата 500 ₽');
    await expect(summary).toBeFocused();
    await expect(summary).toBeInViewport({ratio: 0.9});
    for (const entry of overpaymentEntries) await expect(card.getByTestId(`payment-entry-${entry.id}`)).toContainText('ЮKassa');
  }
  async function openUnknown() {
    await expect(row(intent)).toContainText('Результат возврата неизвестен');
    await row(intent).getByRole('button', {name: 'Открыть возврат', exact: true}).click();
    await verifyCard(returned);
    await expect(refundRow).toBeFocused();
    await expect(refundRow).toHaveAttribute('data-payment-entry-status', 'UNKNOWN');
    await expect(refundRow.getByText('Возврат 300 ₽ · ЮKassa')).toBeInViewport();
    await expect(refundRow.getByRole('status')).toHaveText('Нужна сверка');
    await expect(refundRow.getByRole('status')).toBeInViewport();
    await expect(refundRow.locator('dd').filter({hasText: /^300 ₽$/})).toBeInViewport();
    await expect(refundRow.locator('dd').filter({hasText: /^200 ₽$/})).toBeInViewport();
    expect((await returned.activity()).entries[0]).toMatchObject({id: receipt.id, refunded_minor: 0,
      reserved_minor: 30000, available_minor: 20000});
  }
  async function screenshot(label: string) {
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1)).toBe(true);
    const name = `m8-4a-r1-${label}-${info.project.name}.png`;
    const path = process.env.ASM_BROWSER_REPORT_DIR ? resolve(process.env.ASM_BROWSER_REPORT_DIR, name) : info.outputPath(name);
    await page.screenshot({path, scale: 'css'});
    await info.attach(name, {path, contentType: 'image/png'});
  }

  await refresh();
  await openExcess();
  await openUnknown();
  await page.reload();
  await chooseBusiness(page, owner);
  await openExcess();
  await screenshot('overpayment');
  await openUnknown();
  await screenshot('refund-unknown');

  const recovered = await fixture('browser-runtime', 'refund-review-recover', refundArgs);
  expect(recovered).toMatchObject({provider_post: 0, verification_get: 1, unavailable: 0, delivered: 0,
    provider_refund: lost.provider_refund});
  await expect(refundRow).toHaveAttribute('data-payment-entry-status', 'SUCCEEDED');
  await expect(refundRow.getByRole('status')).toHaveText('Возврат подтверждён');
  await expect(refundRow.getByRole('status')).toBeInViewport();
  await expect(summary).toContainText('Возвращено 300 ₽');
  await expect(row(intent)).toHaveCount(0);
  await screenshot('refund-succeeded');
  const finalEntries = (await returned.activity()).entries;
  expect(finalEntries).toEqual([
    expect.objectContaining({id: receipt.id, refunded_minor: 30000, reserved_minor: 0, available_minor: 20000}),
    expect.objectContaining({id: intent, payment_id: receipt.id, status: 'SUCCEEDED', amount_minor: 30000}),
  ]);
  const refundReplay = await fixture('browser-runtime', 'refund-review-replay', refundArgs);
  expect(refundReplay).toMatchObject({provider_post: 0, verification_get: 0, delivered: 0, provider_refund: lost.provider_refund});
  const excessReplay = await fixture('browser-runtime', 'checkout-reconcile-repeat', secondArgs);
  expect(excessReplay).toEqual({provider_post: 0, verification_get: 0, delivered: 0});
  const repeatedCommand = await page.request.post(refundCommand, {headers: command(refundKey), data: refundData});
  expect(repeatedCommand.status()).toBe(200);
  expect(await repeatedCommand.json()).toEqual({id: intent});

  await page.reload();
  await chooseBusiness(page, owner);
  await openExcess();
  await expect(row(intent)).toHaveCount(0);
  const calendar = page.getByRole('region', {name: 'Календарь мастера', exact: true});
  await calendar.getByRole('button', {name: 'Открыть календарь', exact: true}).click();
  await calendar.getByLabel('Дата календаря', {exact: true}).fill(returned.work.day);
  await calendar.getByTestId(`calendar-entry-${returned.visit.appointment_id}`).getByRole('button', {name: 'Открыть работу', exact: true}).click();
  await expect(calendar.getByTestId(`payment-entry-${intent}`)).toHaveAttribute('data-payment-entry-status', 'SUCCEEDED');
  expect((await readQueue()).items.filter(item => item.scope?.hold_id === overpaid.hold.hold_id)).toEqual([excess]);
  expect((await readQueue()).items.filter(item => item.scope?.hold_id === returned.hold.hold_id)).toEqual([]);
  expect((await overpaid.activity()).entries).toEqual(overpaymentEntries);
  expect((await returned.activity()).entries).toEqual(finalEntries);
  for (const paid of [overpaid, returned]) {
    expect((await paid.booking()).booking).toEqual(paid.visit);
    expect(await paid.calendar()).toEqual([expect.objectContaining({kind: 'APPOINTMENT',
      booking: expect.objectContaining({appointment_id: paid.visit.appointment_id, allocation_id: paid.visit.allocation_id})})]);
  }
  expect(writes).toEqual([]);
  console.log('M8.4A-R1 Chromium', JSON.stringify({viewport: info.project.name, ...await page.viewportSize(),
    overpayment: {task: excess.id, ...overpaid.expectedScope, appointment: overpaid.visit.appointment_id,
      received_minor: excess.amount_minor, overpaid_minor: excess.overpaid_minor, receipts: overpaymentReceipts, second, excessReplay},
    refund: {task: intent, ...returned.expectedScope, appointment: returned.visit.appointment_id, receipts: refundReceipts,
      lost, recovered, refundReplay}, confirmations: [overpaid.applied, returned.applied], read_writes: writes.length}));
});
