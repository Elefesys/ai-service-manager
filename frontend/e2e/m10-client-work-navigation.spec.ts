import {execFile} from 'node:child_process';
import {randomUUID} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {promisify} from 'node:util';
import {expect, test, type Locator, type Page, type Request} from '@playwright/test';
import type {ApprovalCard} from '../src/escalation-api';
import type {DraftCommand} from '../src/intake-api';

type Work = {
  client_id: string; conversation_id: string; request_id: string; quote_id: string;
  order_id: string; session_id: string; bookingPath: string; quotePath: string; quoteCode: string;
};
type GrowingWork = {conversation_id: string; first: string; path: string; second: DraftCommand};
type Fixture = {
  login: string; workspace: string; business: string; otherBusiness: string; actor: string;
  foreignWorkspace: string; foreignBusiness: string; date: string; workLabel: string;
  a: Work & {appointment: string}; b: Work & {hold: string; deadline: string; paymentPath: string};
  review: string; unbound: string; receipt: string; approval: ApprovalCard; expiring: ApprovalCard;
  growing: GrowingWork; growingOnRefresh: GrowingWork;
  escalation: {id: string; conversation_id: string; client_id: string};
};

const fixturePath = process.env.ASM_BROWSER_M101B_FIXTURE;
const passwordPath = process.env.ASM_BROWSER_PASSWORD_FILE;
test.use({timezoneId: 'Asia/Novosibirsk'});

function fixture(): Fixture {
  return JSON.parse(readFileSync(fixturePath!, 'utf8')) as Fixture;
}

async function change(action: 'revoke' | 'restore' | 'expire') {
  const root = resolve(process.cwd(), '..');
  try {
    await promisify(execFile)(process.env.ASM_BROWSER_M101B_PYTHON!,
      ['tests/m10_client_work_navigation_fixtures.py', fixturePath!, action], {cwd: root, timeout: 10_000});
  } catch {
    throw new Error(`U2 fixture action failed: ${action}`);
  }
}

async function signIn(page: Page, f: Fixture) {
  await page.goto('/');
  await page.getByLabel('Логин', {exact: true}).fill(f.login);
  await page.getByLabel('Пароль', {exact: true}).fill(readFileSync(passwordPath!, 'utf8'));
  await page.getByRole('button', {name: 'Войти', exact: true}).click();
}

async function pick(page: Page, business: string) {
  await page.getByRole('button', {name: new RegExp(business)}).click();
  return page.getByRole('region', {name: 'Требует внимания', exact: true});
}

function attention(page: Page) {
  return page.getByRole('region', {name: 'Требует внимания', exact: true});
}

async function openDialogue(page: Page, conversation: string) {
  const dialogs = page.getByRole('region', {name: 'Диалоги', exact: true});
  await dialogs.getByTestId(`conversation-${conversation}`).click();
  const history = page.getByRole('region', {name: 'История сообщений', exact: true});
  await expect(history).toHaveAttribute('id', `conversation-${conversation}`);
  return history;
}

async function readSelection(picker: Locator, count: number) {
  await expect(picker.locator('option')).toHaveCount(count + 1);
  await expect(picker).toBeEnabled();
  return {count, selected: await picker.inputValue()};
}

async function createSecondWork(page: Page, growing: GrowingWork) {
  // Use a separate owner command and measure navigation from the open page.
  const session = await page.request.get('/api/v1/auth/session');
  expect(session.status()).toBe(200);
  const {csrf_token: csrf} = await session.json() as {csrf_token: string};
  const created = await page.request.post(growing.path, {
    headers: {'Origin': new URL(page.url()).origin, 'X-CSRF-Token': csrf, 'Idempotency-Key': randomUUID()},
    data: growing.second,
  });
  expect(created.status()).toBe(200);
  const {request_id: second} = await created.json() as {request_id: string};
  expect(second).not.toBe(growing.first);
  return second;
}

async function refreshWorkList(page: Page, history: Locator, conversation: string) {
  const detailPath = `/conversations/${conversation}/service-requests`;
  const listPath = `${detailPath}/cards`;
  const detailIds: (string | null)[] = [];
  let listReads = 0;
  const record = (request: Request) => {
    if (request.method() !== 'GET') return;
    const url = new URL(request.url());
    if (url.pathname.endsWith(listPath)) listReads++;
    if (url.pathname.endsWith(detailPath)) detailIds.push(url.searchParams.get('request_id'));
  };
  page.on('request', record);
  try {
    const [cards] = await Promise.all([
      page.waitForResponse(response => response.request().method() === 'GET'
        && new URL(response.url()).pathname.endsWith(listPath)),
      history.getByRole('button', {name: 'Обновить карточку заявки', exact: true}).click(),
    ]);
    expect(cards.status()).toBe(200);
    const selection = await readSelection(history.getByLabel('Сохранённая заявка'), 2);
    const visible = await history.getByTestId('service-request-id').allTextContents();
    return {...selection, visible, listReads, detailIds};
  } finally {page.off('request', record);}
}

function watchNavigationWrites(page: Page) {
  const writes: string[] = [];
  page.on('request', request => {
    if (new URL(request.url()).pathname.startsWith('/api/v1/workspaces/') && request.method() !== 'GET') writes.push(request.method());
  });
  return writes;
}

for (const path of ['one-to-two', 'workspace-to-business'] as const) {
  test(`U2 R1 @narrow requires an explicit work choice on ${path}`, async ({page}) => {
    test.skip(!fixturePath || !passwordPath, 'Requires the isolated PostgreSQL U2 fixture');
    const f = fixture();
    const writes = watchNavigationWrites(page);
    await signIn(page, f);
    const {conversation_id: conversation} = path === 'one-to-two' ? f.growing : f.approval;
    let first: string;
    let second: string;
    let workspaceBefore: {count: number; selected: string; visible: string[]} | undefined;

    if (path === 'one-to-two') {
      await pick(page, f.business);
      const history = await openDialogue(page, conversation);
      const picker = history.getByLabel('Сохранённая заявка');
      first = f.growing.first;
      expect(await readSelection(picker, 1)).toEqual({count: 1, selected: first});
      await expect(history.getByTestId('service-request-id')).toHaveText(first);
      second = await createSecondWork(page, f.growing);
      await page.reload();
      await pick(page, f.business);
      await openDialogue(page, conversation);
    } else {
      first = f.approval.request_id;
      second = f.expiring.request_id;
      const history = await openDialogue(page, conversation);
      const picker = history.getByLabel('Сохранённая заявка');
      await readSelection(picker, 2);
      const {count, selected, visible} = await refreshWorkList(page, history, conversation);
      workspaceBefore = {count, selected, visible};
      await pick(page, f.business);
    }

    const history = page.getByRole('region', {name: 'История сообщений', exact: true});
    const picker = history.getByRole('region', {name: 'Работы клиента', exact: true}).getByLabel('Сохранённая заявка');
    const card = history.getByTestId('service-request-id');
    const before = await readSelection(picker, 2);
    const visibleBefore = await card.allTextContents();
    console.log('R1 before pick', JSON.stringify({path, viewport: page.viewportSize(), first, second, before, visibleBefore}));
    expect(await picker.locator('option:not([disabled])').evaluateAll(options =>
      options.map(option => (option as HTMLOptionElement).value).sort())).toEqual([first, second].sort());
    expect(before.selected).toBe('');
    expect(visibleBefore).toEqual([]);
    if (workspaceBefore) expect(workspaceBefore).toEqual({count: 2, selected: '', visible: []});
    await refreshWorkList(page, history, conversation);
    expect(await readSelection(picker, 2)).toEqual(before);
    await expect(card).toHaveCount(0);
    const chosen = path === 'one-to-two' ? second : first;
    await picker.selectOption(chosen);
    await expect(card).toHaveText(chosen);
    const opened = await card.textContent();

    await page.reload();
    await pick(page, f.business);
    await openDialogue(page, conversation);
    await expect(picker).toHaveValue(chosen);
    await expect(card).toHaveText(chosen);
    expect(writes).toEqual([]);
    console.log('R1 result', JSON.stringify({path, viewport: page.viewportSize(), first, second, workspaceBefore, before, opened,
      reloaded: await card.textContent(), pageWrites: writes.length}));
  });
}

test('U2 R2 @narrow requires an explicit work choice on refresh in the open dialogue', async ({page}) => {
  test.skip(!fixturePath || !passwordPath, 'Requires the isolated PostgreSQL U2 fixture');
  const f = fixture();
  const growing = f.growingOnRefresh;
  const {conversation_id: conversation, first} = growing;
  const writes = watchNavigationWrites(page);
  await signIn(page, f);
  await pick(page, f.business);
  const history = await openDialogue(page, conversation);
  const picker = history.getByLabel('Сохранённая заявка');
  const card = history.getByTestId('service-request-id');
  const initial = await readSelection(picker, 1);
  expect(initial).toEqual({count: 1, selected: first});
  await expect(card).toHaveText(first);

  const second = await createSecondWork(page, growing);
  const refreshes = [
    await refreshWorkList(page, history, conversation),
    await refreshWorkList(page, history, conversation),
  ];
  console.log('R2 same tab', JSON.stringify({viewport: page.viewportSize(), first, second, initial, refreshes}));
  const empty = {count: 2, selected: '', visible: [], listReads: 1, detailIds: []};
  expect(refreshes).toEqual([empty, empty]);

  await picker.selectOption(second);
  await expect(card).toHaveText(second);
  const explicit = await refreshWorkList(page, history, conversation);
  expect(explicit).toEqual({count: 2, selected: second, visible: [second], listReads: 1, detailIds: [second]});
  await page.reload();
  await pick(page, f.business);
  await openDialogue(page, conversation);
  await expect(picker).toHaveValue(second);
  await expect(card).toHaveText(second);
  expect(writes).toEqual([]);
  console.log('R2 explicit', JSON.stringify({viewport: page.viewportSize(), first, second,
    refresh: explicit, reloaded: await card.textContent(), pageWrites: writes.length}));
});

async function waitForDelayedRead(page: Page, path: string) {
  let release!: () => void;
  let captured!: (status: number) => void;
  let finished!: () => void;
  const held = new Promise<void>(resolve => {release = resolve;});
  const status = new Promise<number>(resolve => {captured = resolve;});
  const completed = new Promise<void>(resolve => {finished = resolve;});
  await page.route(url => url.pathname === path.split('?')[0], async route => {
    const response = await route.fetch();
    captured(response.status());
    await held;
    try {await route.fulfill({response});} finally {finished();}
  }, {times: 1});
  expect(await status).toBe(200);
  return async () => {release(); await completed;};
}

async function assertWork(card: ReturnType<Page['getByRole']>, work: Work) {
  await expect(card.getByTestId('service-request-id')).toHaveText(work.request_id);
  await expect(card.getByTestId('service-order-id')).toHaveText(work.order_id);
  await expect(card.getByTestId('service-session-id')).toHaveText(work.session_id);
  await expect(card.getByText(`Принятые условия · ${work.quoteCode}`, {exact: true})).toBeVisible();
}

test('U2 @narrow reads the original client, work, visit, payment and decision tasks', async ({page}, info) => {
  test.skip(!fixturePath || !passwordPath, 'Requires the isolated PostgreSQL U2 fixture');
  test.setTimeout(120_000);
  const f = fixture();
  const viewport = page.viewportSize();
  expect(viewport).toEqual(info.project.name === 'chromium-narrow' ? {width:393, height:727} : {width:1280, height:720});
  expect(f.a.client_id).not.toBe(f.b.client_id);
  const root = `/api/v1/workspaces/${f.workspace}`;
  const writes = watchNavigationWrites(page);
  await signIn(page, f);
  const queue = await pick(page, f.business);
  const calendar = page.getByRole('region', {name: 'Календарь мастера'});
  const dialogs = page.getByRole('region', {name: 'Диалоги', exact: true});
  const history = page.getByRole('region', {name: 'История сообщений', exact: true});
  const a = page.getByRole('region', {name: 'Работа из календаря'});
  const b = history.getByRole('region', {name: 'Работа клиента', exact: true});
  const late = queue.getByRole('region', {name: 'Работа из поступления'});
  const receipt = queue.getByRole('region', {name: 'Карточка чека из Action Center'});

  async function visitA() {
    await calendar.getByRole('button', {name: 'Открыть календарь'}).click();
    await calendar.getByLabel('Дата календаря').fill(f.date);
    const slot = calendar.getByTestId(`calendar-entry-${f.a.appointment}`);
    await expect(slot).toContainText('16:00');
    await expect(slot).toContainText(f.workLabel);
    await expect(slot).toContainText(`Клиент №${f.a.client_id}`);
    await slot.getByRole('button', {name: 'Открыть работу'}).click();
    await assertWork(a, f.a);
    await expect(a.getByText('Запись подтверждена.', {exact: true})).toBeVisible();
    await expect(a.getByRole('region', {name: 'Запись сейчас'})).toHaveAttribute('data-booking-id', f.a.appointment);
    await a.getByRole('button', {name: 'Закрыть работу'}).click();
  }

  async function conversationB() {
    const left = dialogs.getByTestId(`conversation-${f.a.conversation_id}`);
    const right = dialogs.getByTestId(`conversation-${f.b.conversation_id}`);
    await expect(left).toContainText(`Клиент №${f.a.client_id}`);
    await expect(right).toContainText(`Клиент №${f.b.client_id}`);
    expect(await left.innerText()).not.toBe(await right.innerText());
    await dialogs.getByRole('button', {name: new RegExp(`Клиент №${f.b.client_id}`)}).click();
    await expect(history.getByRole('region', {name: 'Управление диалогом'}).getByRole('status')).toContainText(/Управление у мастера|Автоматика разрешена/);
    await assertWork(b, f.b);
    await expect(b.getByText('Срок удержания истёк.', {exact: true})).toBeVisible();
    await b.getByRole('button', {name: 'К списку работ'}).click();
    await history.getByRole('region', {name: 'Работы клиента'}).getByRole('button', {name: 'Открыть работу'}).click();
    await assertWork(b, f.b);
  }

  async function paymentAndReceipt() {
    const mismatched = queue.locator(`[data-review-id="${f.unbound}"]`);
    await expect(mismatched).toContainText('заказ не определён');
    await expect(mismatched.getByRole('button')).toHaveCount(0);
    const payment = queue.locator(`[data-review-id="${f.review}"]`);
    await expect(payment).toContainText(/Получено 500\s*₽/);
    await expect(payment).toContainText(f.workLabel);
    await payment.getByRole('button', {name: 'Открыть работу'}).click();
    await assertWork(late, f.b);
    await expect(late.getByRole('region', {name: 'Исходное удержание'})).toHaveAttribute('data-hold-id', f.b.hold);
    await expect(late.getByRole('region', {name: 'Исходное удержание'})).toContainText('Срок удержания истёк.');
    await expect(late.locator(`time[datetime="${f.b.deadline}"]`).first()).toBeVisible();
    await late.getByRole('button', {name: 'Закрыть работу'}).click();
    await queue.getByTestId(`fiscal-task-${f.receipt}`).getByRole('button', {name: 'Открыть карточку чека'}).click();
    await expect(receipt.getByTestId(`fiscal-receipt-${f.receipt}`)).toHaveAttribute('data-fiscal-status', 'REQUIRED');
    await expect(receipt.getByRole('region', {name: 'Запись сейчас'})).toHaveAttribute('data-session-id', f.b.session_id);
    await receipt.getByRole('button', {name: 'Закрыть карточку чека'}).click();
  }

  await visitA();
  await conversationB();
  await paymentAndReceipt();
  await queue.getByTestId(`approval-${f.approval.approval_id}`).click();
  await expect(queue.getByTestId(`approval-detail-${f.approval.approval_id}`)).toContainText('Ожидает решения мастера');
  await queue.getByRole('button', {name: 'К списку согласований'}).click();
  const escalationPath = `${root}/escalations/${f.escalation.id}`;
  const source = page.waitForResponse(response => new URL(response.url()).pathname === escalationPath);
  await queue.getByTestId(`escalation-${f.escalation.id}`).click();
  expect(await (await source).json()).toMatchObject({escalation_id: f.escalation.id, client_id: f.escalation.client_id, status: 'PENDING'});
  await expect(queue.getByRole('region', {name: 'Карточка запроса'}).getByRole('button', {name: 'Сохранить внутренний ответ'})).toBeEnabled();
  await queue.getByRole('button', {name: 'К списку запросов'}).click();

  await dialogs.getByTestId(`conversation-${f.approval.conversation_id}`).click();
  const works = history.getByRole('region', {name: 'Работы клиента'}).getByLabel('Сохранённая заявка');
  await expect(works.locator('option')).toHaveCount(3);
  await expect(works).toHaveValue('');
  await expect(b).toHaveCount(0);
  await works.selectOption(f.approval.request_id);
  await expect(b.getByTestId('service-request-id')).toHaveText(f.approval.request_id);
  await works.selectOption(f.expiring.request_id);
  await expect(b.getByTestId('service-request-id')).toHaveText(f.expiring.request_id);

  await page.reload();
  await pick(page, f.business);
  await visitA();
  await conversationB();
  await paymentAndReceipt();
  const wrongClient = new URL(f.b.bookingPath, page.url());
  wrongClient.searchParams.set('client_id', f.a.client_id);
  expect((await page.request.get(wrongClient.href)).status()).toBe(404);
  const foreign = `/api/v1/workspaces/${f.foreignWorkspace}/businesses/${f.foreignBusiness}/scheduling/day`;
  expect((await page.request.get(foreign)).status()).toBe(403);

  const oldBusiness = await waitForDelayedRead(page, f.b.bookingPath);
  try {
    await pick(page, f.otherBusiness);
    await expect(dialogs.getByTestId(`conversation-${f.b.conversation_id}`)).toHaveCount(0);
    await expect(queue.getByTestId(`fiscal-task-${f.receipt}`)).toHaveCount(0);
    await expect(queue.getByTestId(`approval-${f.approval.approval_id}`)).toHaveCount(0);
    await expect(queue.getByTestId(`escalation-${f.escalation.id}`)).toHaveCount(0);
    await expect(b).toHaveCount(0);
  } finally {await oldBusiness();}
  await expect(b).toHaveCount(0);

  await pick(page, f.business);
  await conversationB();
  const revoked = await waitForDelayedRead(page, f.b.bookingPath);
  let membershipRevoked = false;
  try {
    await change('revoke');
    membershipRevoked = true;
    await page.evaluate(() => window.dispatchEvent(new Event('focus')));
    await expect(queue).toHaveCount(0);
    await expect(b).toHaveCount(0);
    await revoked();
    await expect(b).toHaveCount(0);
  } finally {
    await revoked();
    if (membershipRevoked) await change('restore');
  }
  expect(writes).toEqual([]);
  console.log('U2', JSON.stringify({viewport, a: f.a, b: f.b, receipt: f.receipt, review: f.review,
    approval: f.approval.approval_id, escalation: f.escalation.id, foreign: 403, wrongClient: 404,
    delayedReads: 2, writes: writes.length}));
});

test('U2 @narrow decides once across tabs and rereads an expired approval', async ({page, context}) => {
  test.skip(!fixturePath || !passwordPath, 'Requires the isolated PostgreSQL U2 fixture');
  test.setTimeout(90_000);
  const f = fixture();
  await signIn(page, f);
  await pick(page, f.business);
  const other = await context.newPage();
  await other.goto('/');
  await pick(other, f.business);

  async function open(tab: Page, card: ApprovalCard) {
    await attention(tab).getByTestId(`approval-${card.approval_id}`).click();
    const detail = attention(tab).getByTestId(`approval-detail-${card.approval_id}`);
    await expect(detail).toContainText('Ожидает решения мастера');
    await detail.getByLabel('Цена, ₽').fill('3950,01');
    await detail.getByLabel('Длительность следующего сеанса, мин').fill('75');
    return detail;
  }

  async function decide(tab: Page, card: ApprovalCard) {
    const result = tab.waitForResponse(response => response.request().method() === 'POST' &&
      new URL(response.url()).pathname.endsWith(`/approvals/${card.approval_id}`));
    await attention(tab).getByTestId(`approval-detail-${card.approval_id}`)
      .getByRole('button', {name: 'Подтвердить условия'}).click();
    const response = await result;
    return {status: response.status(), body: await response.json()};
  }

  await open(page, f.approval);
  await open(other, f.approval);
  const accepted = await decide(page, f.approval);
  expect(accepted.status).toBe(200);
  expect(accepted.body).toMatchObject({status: 'APPROVED', decision: {terms: {amount_minor: 395001, occupied_minutes: 75}}});
  const repeated = await decide(other, f.approval);
  expect(repeated).toEqual(accepted);
  await expect(attention(other).getByTestId(`approval-detail-${f.approval.approval_id}`)).toContainText('Условия подтверждены');
  const expired = await open(other, f.expiring);
  await change('expire');
  const rejected = await decide(other, f.expiring);
  expect(rejected).toEqual({status: 409, body: {error: {code: 'APPROVAL_EXPIRED'}}});
  await expect(expired).toContainText('Срок истёк');
  await other.reload();
  await pick(other, f.business);
  await attention(other).getByTestId(`approval-${f.expiring.approval_id}`).click();
  await expect(expired).toContainText('Срок истёк');
  await expect(expired.getByRole('button', {name: 'Подтвердить условия'})).toHaveCount(0);
  console.log('U2 decisions', JSON.stringify({approval: f.approval.approval_id,
    decision: accepted.body.decision.decision_id, first: accepted.status, repeat: repeated.status,
    expired: f.expiring.approval_id, rejected}));
});
