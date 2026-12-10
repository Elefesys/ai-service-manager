import {readFileSync} from 'node:fs';
import {expect, test, type Page} from '@playwright/test';

type Fixture = {
  kind: 'queue' | 'payment' | 'crowded' | 'expires';
  login: string;
  workspace: string;
  label: string;
  markers: string[];
  neighbor?: string;
  retry?: string;
  unknown?: string;
  inbox?: string;
  message?: string;
  outbox?: string;
  payment?: string;
  neighborWorkspace?: string;
  unknownCorrelation?: string;
  unknownStartedAt?: string;
  expiredRead?: 'job' | 'snapshot';
};

const dataPath = process.env.ASM_BROWSER_U67_FIXTURE;
const passwordPath = process.env.ASM_BROWSER_U67_PASSWORD_FILE;
const fixture = dataPath ? JSON.parse(readFileSync(dataPath, 'utf8')) as Fixture : undefined;
test.skip(!fixture || !passwordPath, 'Requires isolated U6/U7 PostgreSQL and domain fixtures');

test.beforeEach(async ({page}, info) => {
  await page.setViewportSize(info.project.name === 'chromium-narrow'
    ? {width: 393, height: 727}
    : {width: 1280, height: 720});
  await page.goto('/ops/');
  await page.getByLabel('Логин', {exact: true}).fill(fixture!.login);
  await page.getByLabel('Пароль', {exact: true}).fill(readFileSync(passwordPath!, 'utf8'));
  await page.getByRole('button', {name: 'Войти в Platform Ops', exact: true}).click();
  await expect(page.getByRole('button', {name: 'Выйти из Platform Ops', exact: true})).toBeVisible();
});

const incidents = (page: Page) => page.getByRole('region', {name: 'Инциденты и восстановление'});
const card = (page: Page) => page.getByRole('region', {name: 'Карточка инцидента'});
const receipt = (page: Page) => card(page).getByRole('region', {name: 'Результат команды'});
const suffix = (id: string) => id.slice(-12);

async function workspace(page: Page, name: string) {
  await page.getByRole('region', {name: 'Рабочие пространства'})
    .getByRole('button', {name: new RegExp(name)}).click();
  await expect(incidents(page)).toBeVisible();
}

function commandResponse(page: Page, action: string, id: string) {
  const path = '/api/v1/ops/workspaces/' + fixture!.workspace + '/recovery/' + action + '/' + id;
  return page.waitForResponse(response =>
    new URL(response.url()).pathname === path && response.request().method() === 'POST');
}

async function confirm(page: Page, action: 'Retry' | 'Replay' | 'Resync', id: string) {
  await card(page).getByLabel('Основание').fill('Проверка сохранённой записи');
  const observed = commandResponse(page, action.toLowerCase(), id);
  await card(page).getByRole('button', {name: 'Подтвердить ' + action}).click();
  const response = await observed;
  expect(response.status()).toBe(200);
  await expect(receipt(page)).toBeVisible();
  return {body: await response.json(), key: await response.request().headerValue('idempotency-key')};
}

async function checkResult(page: Page, action: string, id: string) {
  const observed = commandResponse(page, action, id);
  await card(page).getByRole('button', {name: 'Проверить результат'}).click();
  const response = await observed;
  expect(response.status()).toBe(200);
  return {body: await response.json(), key: await response.request().headerValue('idempotency-key')};
}

async function privateAndResponsive(page: Page) {
  for (const marker of fixture!.markers) await expect(page.locator('main')).not.toContainText(marker);
  const viewport = page.viewportSize()!;
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(viewport.width);
}

test('@narrow queue U6 and U7 through actual selected records', async ({page}, info) => {
  test.skip(fixture?.kind !== 'queue', 'Requires U6/U7 queue data');
  const f = fixture!;
  await workspace(page, f.neighbor!);
  await expect(incidents(page)).toContainText('Записей для диагностики и восстановления нет.');
  await workspace(page, f.label);
  await incidents(page).getByRole('button', {name: 'Задание #' + suffix(f.unknown!), exact: true}).click();
  await expect(card(page)).toContainText('UNKNOWN_EXTERNAL_RESULT');
  await expect(card(page)).toContainText('Начало внешней отправки');
  await expect(card(page)).toContainText('Команда недоступна');
  await expect(card(page).getByRole('button', {name: 'Подтвердить Retry'})).toHaveCount(0);

  await incidents(page).getByRole('button', {name: 'Задание #' + suffix(f.retry!), exact: true}).click();
  await expect(card(page)).toContainText('DEPENDENCY_UNAVAILABLE');
  const accepted = await confirm(page, 'Retry', f.retry!);
  expect(accepted.body).toMatchObject({
    status: 'ACCEPTED', reason_code: 'RETRY_SCHEDULED', job_id: f.retry, outbox_id: f.outbox,
  });
  const path = '/api/v1/ops/workspaces/' + f.workspace + '/diagnostics';
  await expect.poll(async () => {
    const snapshot = await page.request.get(path);
    const data = await snapshot.json();
    return data.items.find((item: {id: string}) => item.id === f.retry)?.delivery_status;
  }).toBe('SENT');
  await incidents(page).getByRole('button', {name: 'Обновить инциденты'}).click();
  await expect(card(page)).toContainText('SUCCEEDED');
  await expect(card(page)).toContainText('SENT');
  expect(await checkResult(page, 'retry', f.retry!)).toEqual(accepted);

  await incidents(page).getByRole('button', {name: 'Входящее событие #' + suffix(f.inbox!), exact: true}).click();
  const replayed = await confirm(page, 'Replay', f.inbox!);
  expect(replayed.body).toMatchObject({
    status: 'COMPLETED', reason_code: 'ALREADY_APPLIED', inbox_id: f.inbox, message_id: f.message,
  });
  expect(await checkResult(page, 'replay', f.inbox!)).toEqual(replayed);
  await privateAndResponsive(page);
  console.info('U6/U7 queue', info.project.name, page.viewportSize(), 'UNKNOWN fenced; original job SENT; original Inbox and Message retained.');
});

test('@narrow payment U7 Resync observes only the chosen TEST object', async ({page}, info) => {
  test.skip(fixture?.kind !== 'payment', 'Requires U7 payment data');
  const f = fixture!;
  await workspace(page, f.label);
  const openPayment = () => incidents(page).getByRole('button', {name: 'Платёж #' + suffix(f.payment!), exact: true}).click();
  await openPayment();
  const payment = card(page).getByRole('region', {name: 'Метаданные платёжной сверки'});
  await expect(payment.getByText('pending', {exact: true})).toBeVisible();
  await expect(payment.getByText('Результат сверки', {exact: true})).toHaveCount(0);
  const confirmed = await confirm(page, 'Resync', f.payment!);
  expect(confirmed.body).toMatchObject({status: 'COMPLETED', reason_code: 'PAYMENT_CONFIRMED', target_id: f.payment});
  expect(confirmed.body.result_id).toBeTruthy();
  expect(await checkResult(page, 'resync', f.payment!)).toEqual(confirmed);
  async function checkReconciledCard() {
    await expect(card(page)).toContainText('DONE');
    await expect(card(page)).toContainText('RECONCILED');
    await expect(payment.getByText('Статус checkout', {exact: true}).locator('..')).toContainText('pending');
    await expect(payment.getByText('Результат сверки', {exact: true}).locator('..')).toContainText('succeeded');
    await expect(payment.getByText('Время подтверждения сверки', {exact: true}).locator('..').locator('time')).toBeVisible();
  }
  await incidents(page).getByRole('button', {name: 'Обновить инциденты'}).click();
  await checkReconciledCard();
  await page.reload();
  await openPayment();
  await checkReconciledCard();
  await privateAndResponsive(page);
  console.info('R1 payment', info.project.name, page.viewportSize(), 'checkout pending and reconciled succeeded after refresh and reload.');
});

test('@narrow crowded opens the exact job from the health summary', async ({page}, info) => {
  test.skip(fixture?.kind !== 'crowded', 'Requires the crowded R1 queue');
  const f = fixture!;
  await workspace(page, f.label);
  const diagnostics = incidents(page);
  await expect(diagnostics.getByRole('button', {name: /^Задание #/})).toHaveCount(20);
  await expect(diagnostics.getByRole('button', {name: 'Задание #' + suffix(f.unknown!), exact: true})).toHaveCount(0);
  const summary = page.getByRole('region', {name: 'Задания', exact: true});
  await expect(summary).toContainText(f.unknownCorrelation!);
  const read = page.waitForResponse(response => {
    const url = new URL(response.url());
    return url.pathname === `/api/v1/ops/workspaces/${f.workspace}/diagnostics`
      && url.searchParams.get('job_id') === f.unknown;
  });
  await summary.getByRole('button', {name: 'Открыть исходное задание'}).click();
  const response = await read;
  expect(response.status()).toBe(200);
  const detail = await response.json();
  expect(detail.items).toHaveLength(1);
  expect(detail.items[0]).toMatchObject({
    id: f.unknown, correlation_id: f.unknownCorrelation, blocked_reason: 'UNKNOWN_EXTERNAL_RESULT',
  });
  await expect(card(page)).toContainText(f.unknown!);
  await expect(card(page)).toContainText(f.unknownCorrelation!);
  await expect(card(page)).toContainText('UNKNOWN_EXTERNAL_RESULT');
  await expect(card(page).getByText('Начало внешней отправки').locator('..').locator('time'))
    .toHaveAttribute('datetime', f.unknownStartedAt!);
  await expect(card(page).getByRole('button', {name: 'Подтвердить Retry'})).toHaveCount(0);
  expect((await page.request.get(
    `/api/v1/ops/workspaces/${f.neighborWorkspace}/diagnostics?job_id=${f.unknown}`,
  )).status()).toBe(404);
  await privateAndResponsive(page);
  await workspace(page, f.neighbor!);
  await expect(incidents(page)).toContainText('Записей для диагностики и восстановления нет.');
  await expect(card(page)).toHaveCount(0);
  console.info('R1 crowded', info.project.name, page.viewportSize(), '20 newer jobs; exact UNKNOWN opened; neighbor 404 and card cleared.');
});

test('@narrow expires closes Ops on the first diagnostic denial', async ({page}, info) => {
  test.skip(fixture?.kind !== 'expires', 'Requires the R2 session timing fixture');
  const f = fixture!;
  await workspace(page, f.label);
  await expect(incidents(page).getByRole('button', {name: /^Задание #/}).first()).toBeVisible();
  await expect(card(page)).toHaveCount(0);

  const jobId = f.expiredRead === 'job' ? f.unknown! : null;
  if (jobId) {
    await expect(incidents(page).getByRole('button', {name: /^Задание #/})).toHaveCount(20);
    await expect(incidents(page).getByRole('button', {name: 'Задание #' + suffix(jobId), exact: true})).toHaveCount(0);
  }
  const matches = (url: URL) => url.pathname === `/api/v1/ops/workspaces/${f.workspace}/diagnostics`
    && url.searchParams.get('job_id') === jobId;
  await page.route(matches, route => route.continue({
    headers: {...route.request().headers(), 'x-u67-test-expiry': '1'},
  }));
  const probes: string[] = [];
  page.on('request', request => {
    if (new URL(request.url()).pathname === '/api/v1/ops/auth/session') probes.push(request.method());
  });
  const captured = page.waitForResponse(response => matches(new URL(response.url())));
  if (jobId) {
    await page.getByRole('region', {name: 'Задания', exact: true})
      .getByRole('button', {name: 'Открыть исходное задание'}).click();
  } else {
    await incidents(page).getByRole('button', {name: 'Обновить инциденты'}).click();
  }
  const response = await captured;
  expect(response.status()).toBe(401);
  expect(await response.json()).toEqual({error: {code: 'SESSION_REQUIRED'}});
  expect(await response.headerValue('cache-control')).toBe('no-store');
  await expect(page.getByRole('button', {name: 'Войти в Platform Ops'})).toBeVisible();
  await expect(incidents(page)).toHaveCount(0);
  await expect(card(page)).toHaveCount(0);
  await expect(page.getByRole('region', {name: 'Рабочие пространства'})).toHaveCount(0);
  expect(probes).toEqual([]);
  await privateAndResponsive(page);
  console.info('R2 expiry', info.project.name, page.viewportSize(), f.expiredRead, 'first diagnostic response 401; Ops data cleared without a session probe.');
});
