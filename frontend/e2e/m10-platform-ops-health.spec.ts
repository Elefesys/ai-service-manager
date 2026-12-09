import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { expect, test, type Page, type Route } from '@playwright/test';

const fixturePath = process.env.ASM_BROWSER_U4_FIXTURE;
const fixture = fixturePath ? JSON.parse(readFileSync(fixturePath, 'utf8')) as {
  workspace: string;
  neighbor: string;
  operator: string;
  ownerLogin: string;
  operatorLogin: string;
  successorLogin: string;
  workspaceLabel: string;
  neighborLabel: string;
  markers: string[];
} : null;
const passwordPath = process.env.ASM_BROWSER_U4_PASSWORD_FILE;
const password = passwordPath ? readFileSync(passwordPath, 'utf8') : '';
const successorPasswordPath = process.env.ASM_BROWSER_U4_SUCCESSOR_PASSWORD_FILE;
const successorPassword = successorPasswordPath ? readFileSync(successorPasswordPath, 'utf8') : '';
const python = process.env.ASM_BROWSER_U4_PYTHON;
const revokeFixture = fileURLToPath(new URL('../../tests/m10_platform_ops_fixtures.py', import.meta.url));

test.skip(!fixture || !password || !successorPassword || !python, 'Requires the isolated PostgreSQL U4 fixture');

function deferred() {
  let resolve!: () => void;
  const promise = new Promise<void>((complete) => { resolve = complete; });
  return { promise, resolve };
}

async function holdOne(page: Page, path: string) {
  const arrive = deferred();
  const release = deferred();
  const complete = deferred();
  const url = '**' + path;
  const intercept = async (route: Route) => {
    try {
      const response = await route.fetch();
      expect(response.status()).toBe(200);
      arrive.resolve();
      await release.promise;
      // Selection and revocation abort the old fetch. Chromium may already have canceled it.
      await route.fulfill({ response }).catch(() => undefined);
    } finally {
      complete.resolve();
    }
  };
  await page.route(url, intercept, { times: 1 });
  return {
    arrived: arrive.promise,
    async finish() { release.resolve(); await complete.promise; },
    release: release.resolve,
  };
}

function responseAt(page: Page, path: string, method: 'GET' | 'POST') {
  return page.waitForResponse(response => new URL(response.url()).pathname === path &&
    response.request().method() === method);
}

async function submitLogin(page: Page, login: string, password: string) {
  await page.getByLabel('Логин').fill(login);
  await page.getByLabel('Пароль').fill(password);
  await page.getByRole('button', { name: 'Войти в Platform Ops' }).click();
}

test('@narrow U4-R1 finds the incident and hands over the open tab after revocation', async ({ page, browser, baseURL }, info) => {
  if (!fixture || !python) throw new Error('U4 fixture unavailable');
  const listApi = '/api/v1/ops/workspaces';
  const healthA = listApi + '/' + fixture.workspace + '/health';
  const healthB = listApi + '/' + fixture.neighbor + '/health';

  const owner = await browser.newContext({ baseURL, viewport: page.viewportSize() ?? undefined });
  try {
    const ownerPage = await owner.newPage();
    await ownerPage.goto('/');
    await ownerPage.getByLabel('Логин').fill(fixture.ownerLogin);
    await ownerPage.getByLabel('Пароль').fill(password);
    await ownerPage.getByRole('button', { name: 'Войти', exact: true }).click();
    await expect(ownerPage.getByText('ACTIVE SESSION')).toBeVisible();
    await ownerPage.goto('/ops/');
    await expect(ownerPage.getByRole('alert')).toContainText('Доступ к диагностике закрыт');
    await expect(ownerPage.getByRole('heading', { name: 'Рабочие пространства' })).toHaveCount(0);
    for (const path of [listApi, healthA, healthB]) {
      const denied = await ownerPage.request.get(path);
      expect(denied.status()).toBe(403);
      expect(await denied.json()).toEqual({ error: { code: 'ACCESS_DENIED' } });
    }
  } finally { await owner.close(); }

  await page.goto('/ops/');
  await expect(page.getByText('Проверка готовности пройдена')).toBeVisible();
  expect((await page.request.get(listApi)).status()).toBe(401);
  const initialDirectory = responseAt(page, listApi, 'GET');
  await submitLogin(page, fixture.operatorLogin, password);
  const initialResponse = await initialDirectory;
  expect(initialResponse.status()).toBe(200);
  expect((await initialResponse.json()).items).toEqual(['line-17', 'line-23'].map(label => {
    const incident = label === fixture.workspaceLabel;
    return {
      id: incident ? fixture.workspace : fixture.neighbor,
      label,
      status: 'ACTIVE',
      has_dead_jobs: incident,
    };
  }));
  const directory = page.getByRole('region', { name: 'Рабочие пространства' });
  const marked = directory.getByRole('button', { name: /Ошибка задания \(DEAD\)/ });
  const unmarked = directory.getByRole('button', { name: fixture.neighborLabel, exact: true });
  await expect(marked).toHaveCount(1);
  await expect(marked).toContainText(fixture.workspaceLabel);
  await expect(unmarked).toBeVisible();
  expect(await page.request.get('/health/ready').then(response => response.status())).toBe(200);
  await marked.click();

  const card = page.getByRole('region', { name: 'Диагностика рабочего пространства' });
  const a = card.getByRole('heading', { name: fixture.workspaceLabel, exact: true });
  const b = card.getByRole('heading', { name: fixture.neighborLabel, exact: true });
  const outbox = card.getByRole('region', { name: 'Outbox', exact: true });
  const inbox = card.getByRole('region', { name: 'Inbox', exact: true });
  const refresh = card.getByRole('button', { name: 'Обновить диагностику' });
  await expect(a).toBeVisible();
  await expect(outbox).toContainText('Ожидают: 2');
  await expect(outbox).toContainText('Старейшая запись ждёт 20 мин.');
  await expect(inbox).toContainText('Ожидают: 1');
  await expect(card).toContainText('Просроченные захваты · 1');
  await expect(card).toContainText('Завершились с ошибкой (DEAD) · 1');
  await expect(card).toContainText('DEPENDENCY_UNAVAILABLE');
  await expect(card).toContainText('Наблюдения ещё не было');
  await expect(card).toContainText('Наблюдение устарело');
  await expect(card).toContainText('Источник недоступен');
  for (const marker of fixture.markers) await expect(page.locator('body')).not.toContainText(marker);
  expect(await page.evaluate(() => ({
    cookie: document.cookie, local: localStorage.length, session: sessionStorage.length,
  }))).toEqual({ cookie: '', local: 0, session: 0 });

  const search = page.getByLabel('Поиск по служебной метке или ID');
  await search.fill(fixture.workspaceLabel);
  await page.getByRole('button', { name: 'Найти' }).click();
  await expect(marked).toBeVisible();
  await expect(unmarked).toHaveCount(0);
  await search.clear();
  await page.getByRole('button', { name: 'Найти' }).click();
  await expect(unmarked).toBeVisible();
  const delayedA = await holdOne(page, healthA);
  try {
    await refresh.click();
    await delayedA.arrived;
    await unmarked.click();
    await expect(b).toBeVisible();
    await delayedA.finish();
    await expect(a).toHaveCount(0);
    await expect(outbox).toContainText('Ожидают: 0');
    await expect(inbox).toContainText('Ожидают: 0');
    await expect(outbox).not.toContainText('Старейшая запись');
  } finally { delayedA.release(); }

  await page.reload();
  await expect(b).toBeVisible();
  await refresh.click();
  await expect(b).toBeVisible();

  const delayedBeforeRevocation = await holdOne(page, healthA);
  try {
    await marked.click();
    await delayedBeforeRevocation.arrived;
    await unmarked.click();
    await expect(b).toBeVisible();
    execFileSync(python, [revokeFixture, 'revoke', fixture.operator], { stdio: 'pipe' });
    const forbidden = page.waitForResponse((response) =>
      new URL(response.url()).pathname === healthB && response.status() === 403);
    await refresh.click();
    expect((await forbidden).status()).toBe(403);
    await expect(page.getByRole('alert')).toContainText('Доступ к диагностике закрыт');
    await expect(card).toHaveCount(0);
    await expect(directory).toHaveCount(0);
    await delayedBeforeRevocation.finish();
    await expect(a).toHaveCount(0);
    await expect(b).toHaveCount(0);
    await expect(page.getByRole('region', { name: 'Outbox' })).toHaveCount(0);
    expect(await page.evaluate(() => window.history.state?.opsWorkspace)).toBeNull();
    expect((await page.request.get(listApi)).status()).toBe(403);
    await expect(page.getByRole('heading', { name: 'Смена оператора' })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Войти в Platform Ops' })).toHaveCount(0);
  } finally { delayedBeforeRevocation.release(); }

  const previous = await browser.newContext({ baseURL, storageState: await page.context().storageState() });
  try {
    expect((await previous.request.get(listApi)).status()).toBe(403);
    const reopened = await previous.newPage();
    await reopened.goto('/ops/');
    await expect(reopened.getByRole('alert')).toContainText('Доступ к диагностике закрыт');
    let redirectedLoginRequests = 0;
    reopened.on('request', request => {
      if (new URL(request.url()).pathname === '/api/v1/ops/auth/login') redirectedLoginRequests++;
    });
    await submitLogin(reopened, fixture.successorLogin, successorPassword);
    await expect(reopened.getByRole('heading', { name: 'Смена оператора' })).toBeVisible();
    expect(redirectedLoginRequests).toBe(0);
    await reopened.close();

    const logout = responseAt(page, '/api/v1/ops/auth/logout', 'POST');
    await page.getByRole('button', { name: 'Завершить сессию оператора' }).click();
    expect((await logout).status()).toBe(204);
    await expect(card).toHaveCount(0);
    const nextLogin = responseAt(page, '/api/v1/ops/auth/login', 'POST');
    const nextDirectory = responseAt(page, listApi, 'GET');
    await submitLogin(page, fixture.successorLogin, successorPassword);
    expect((await nextLogin).status()).toBe(200);
    expect((await nextDirectory).status()).toBe(200);
    await expect(marked).toContainText(fixture.workspaceLabel);
    await expect(card).toHaveCount(0);
    expect((await previous.request.get(listApi)).status()).toBe(401);
    expect((await previous.request.get(healthA)).status()).toBe(401);
  } finally { await previous.close(); }

  const size = page.viewportSize();
  expect(size).toEqual(info.project.name === 'chromium-narrow'
    ? { width: 393, height: 727 } : { width: 1280, height: 720 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(size!.width);
  console.info('U4-R1 AFTER', info.project.name, size, fixture.workspaceLabel,
    'marked before opening, outbox 2 / oldest 20 min / DEAD, neighbor 0, OWNER 403, revoked 403, logout 204, successor login and list 200, previous session 401');
});
