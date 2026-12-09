import { execFile } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { promisify } from 'node:util';
import { expect, test } from '@playwright/test';
import type { Page } from '@playwright/test';
import type { OwnerUsage, UsagePeriod } from '../src/owner-settings-api';

const fixtureFile = process.env.ASM_BROWSER_M101C_FIXTURE;
const python = process.env.ASM_BROWSER_M101C_PYTHON;
const passwordFile = process.env.ASM_BROWSER_PASSWORD_FILE;
const baseline = process.env.ASM_BROWSER_M101C_BASELINE === '1';

type Publication = { release: string; version: string; publishedAt: string; minutes: number };

function deferred() {
  let resolve!: () => void;
  const promise = new Promise<void>(done => { resolve = done; });
  return { promise, resolve };
}

test('U3 keeps the published consultation separate from its draft @narrow', async ({ page }) => {
  test.skip(!fixtureFile || !passwordFile || !python, 'requires the prepared PostgreSQL U3 fixture');
  test.setTimeout(75_000);
  const fixture = JSON.parse(readFileSync(fixtureFile!, 'utf8')) as {
    workspace: string; a: string; b: string; foreignWorkspace: string; foreignBusiness: string;
    login: string; lastCheck: string; knowledgeBuild: string; portfolioBuild: string;
    initial: { a: Publication; b: Publication }; period: { from: string; to: string };
  };
  const path = `/api/v1/workspaces/${fixture.workspace}/businesses`;
  const overview = page.getByRole('region', { name: 'Обзор бизнеса' });
  const published = page.getByRole('region', { name: 'Опубликованные сведения' });
  const editor = page.getByRole('region', { name: 'Настройки бизнеса', exact: true });
  const telegram = overview.getByRole('region', { name: 'Telegram' });
  const usage = overview.getByRole('region', { name: 'Использование ИИ' });
  const browserWrites: string[] = [];
  page.on('request', request => {
    const url = new URL(request.url());
    if (url.pathname.startsWith('/api/v1/') && !url.pathname.startsWith('/api/v1/auth/') && request.method() !== 'GET') {
      browserWrites.push(`${request.method()} ${url.pathname}`);
    }
  });
  const helper = (operation: 'consumer' | 'observe' | 'revoke') => promisify(execFile)(python!, [
    resolve('../tests/m10_owner_settings_overview_fixtures.py'), operation, fixtureFile!,
  ], { cwd: resolve('..'), timeout: 10_000 });
  async function consumer(stage: string, a: Publication, b: Publication) {
    const { stdout } = await helper('consumer');
    const actual = JSON.parse(stdout);
    expect(actual).toEqual([a, b].map(({ release, minutes }) => ({ release, minutes })));
    console.log('U3 assessment consumer', JSON.stringify({ stage, viewport: page.viewportSize(), actual }));
  }
  async function choose(label: 'Студия А' | 'Студия Б', duration: number) {
    await page.getByRole('button', { name: label }).click({ timeout: 10_000 });
    await expect(published).toContainText(`${duration} мин`);
    if (!baseline) {
      await expect(overview).toContainText(label);
      await expect(overview.getByRole('region', { name: 'Опубликованные настройки' })).toContainText(`${duration} мин`);
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize()!.width);
  }
  async function usagePeriod() {
    await usage.getByLabel('Начало периода (UTC)').fill(fixture.period.from.slice(0, 16));
    await usage.getByLabel('Конец периода (UTC)').fill(fixture.period.to.slice(0, 16));
    const response = page.waitForResponse(response => response.url().includes('/ai-usage?') && new URL(response.url()).searchParams.get('from')?.startsWith(fixture.period.from.slice(0, 16)) === true);
    await usage.getByRole('button', { name: 'Показать использование' }).click();
    return response;
  }

  await page.goto('/');
  await page.getByLabel('Логин').fill(fixture.login, { timeout: 10_000 });
  await page.getByLabel('Пароль').fill(readFileSync(passwordFile!, 'utf8'));
  await page.getByRole('button', { name: 'Войти', exact: true }).click();
  await choose('Студия А', 45);
  await consumer('before', fixture.initial.a, fixture.initial.b);
  if (!baseline) {
    await expect(telegram).toContainText('Права требуют повторной проверки.');
    await expect(telegram.locator('time')).toHaveAttribute('datetime', fixture.lastCheck);
    const observed = (await helper('observe')).stdout.trim();
    await overview.getByRole('button', { name: 'Обновить обзор' }).click();
    await expect(telegram).toContainText('Недостаточно прав');
    await expect(telegram.locator('time')).toHaveAttribute('datetime', observed);
    console.log('U3 Telegram', JSON.stringify({ oldObservation: fixture.lastCheck, recordedMissingRights: observed }));
    const plan = overview.getByRole('region', { name: 'План Workspace' });
    await expect(plan).toContainText('test_messaging · редакция 1');
    await expect(plan).toContainText('Ручные ответы в переписке · Доступно');
    const billingPath = `/api/v1/workspaces/${fixture.workspace}/billing`;
    const legacy = await page.request.get(billingPath);
    const product = await page.request.get(`${billingPath}?include_product=true`);
    expect(legacy.status()).toBe(200);
    expect(product.status()).toBe(200);
    expect((await legacy.json()).decisions.map(({ key }: { key: string }) => key)).not.toContain('messaging.manual_send');
    expect((await product.json()).decisions).toEqual([{ key: 'messaging.manual_send', type: 'ENABLED', reason: null, limit: null }]);
    expect((await page.request.get(`${billingPath}?include_product=true&include_product=false`)).status()).toBe(422);
    await plan.getByRole('link', { name: 'Подписка и возможности' }).click();
    await expect(page.getByRole('heading', { name: 'Подписка и возможности', exact: true })).toBeVisible();
    await overview.getByRole('link', { name: 'Открыть редактор настроек' }).click();
  }
  await editor.getByLabel('Длительность, минуты 1').fill('60');
  await editor.getByRole('button', { name: 'Сохранить черновик' }).click();
  const preview = editor.getByRole('region', { name: 'Предпросмотр публикации' });
  await expect(preview.getByRole('button', { name: 'Проверить и показать предпросмотр' })).toBeEnabled();
  await preview.getByText('Сведения сохранённого черновика').click();
  await expect(preview).toContainText('60 мин');
  await expect(published).toContainText('45 мин');
  if (!baseline) await expect(overview).toContainText(fixture.initial.a.release);
  expect(browserWrites).toEqual([`PUT ${path}/${fixture.a}/configuration/draft`]);
  await consumer('draft', fixture.initial.a, fixture.initial.b);
  await choose('Студия Б', 90);
  if (!baseline) {
    await expect(telegram).toContainText('Наблюдений ещё не было');
    await expect(telegram.locator('time')).toHaveCount(0);
    await expect(overview).toContainText(fixture.initial.b.release);
  }
  await choose('Студия А', 45);
  if (!baseline) {
    await overview.getByRole('button', { name: 'Открыть источники' }).click();
    await expect(editor.getByRole('heading', { name: 'Источники для поиска' })).toBeVisible();
    await overview.getByRole('link', { name: 'Открыть портфолио' }).click();
  }
  const publish = editor.getByRole('button', { name: 'Опубликовать настройки и портфолио' });
  await expect(publish).toBeEnabled();
  await publish.click();
  await expect(published).toContainText('60 мин');
  const activeReply = await page.request.get(`${path}/${fixture.a}/configuration/active`);
  expect(activeReply.status()).toBe(200);
  const active = await activeReply.json();
  const current: Publication = { release: active.release_id, publishedAt: active.published_at,
    version: active.activation_version, minutes: active.bundle.services[0].duration.minutes };
  expect(current.minutes).toBe(60);
  expect(current.release).not.toBe(fixture.initial.a.release);
  expect(Number(current.version)).toBe(Number(fixture.initial.a.version) + 1);
  await consumer('published', current, fixture.initial.b);
  if (!baseline) {
    const settings = overview.getByRole('region', { name: 'Опубликованные настройки' });
    await expect(settings).toContainText(current.release);
    await expect(settings.locator('time')).toHaveAttribute('datetime', current.publishedAt);
    const portfolio = await (await page.request.get(`${path}/${fixture.a}/portfolio`)).json();
    expect(portfolio.active_knowledge_build_id).toBe(fixture.knowledgeBuild);
    expect(portfolio.active_portfolio_build_id).toBe(fixture.portfolioBuild);
    await expect(settings).toContainText('Ревизий в опубликованном наборе — 1');
    await expect(settings).toContainText('Работ в опубликованном наборе — 1');
    const reply = await usagePeriod();
    expect(reply.status()).toBe(200);
    const result = await reply.json();
    expect(result.period).toEqual({ from: '2026-01-01T00:00:00.000000Z', to: '2026-01-02T00:00:00.000000Z' });
    expect(result).toMatchObject({ observed_calls: 4, unknown_cost_calls: 1, pending_reservations: 1, unverified_attempts: 2 });
    await expect(usage.locator('dl dd')).toHaveText(['4', '1', '1', '2']);
    await expect(usage).toContainText('0,030000001 RUB');
    await expect(usage).toContainText('0,015 USD');
    await expect(usage).toContainText('Резервы незавершённых попыток');
    await expect(usage).toContainText('С неизвестной стоимостью');
    console.log('U3 usage', JSON.stringify(result));
  }
  await page.reload();
  await choose('Студия Б', 90);
  await choose('Студия А', 60);
  expect(browserWrites).toEqual([
    `PUT ${path}/${fixture.a}/configuration/draft`, `POST ${path}/${fixture.a}/portfolio/publish`,
  ]);
  if (baseline) {
    await expect(overview).toHaveCount(0);
    const period = '?from=2026-01-01T00:00:00Z&to=2026-01-02T00:00:00Z';
    expect((await page.request.get(`${path}/${fixture.a}/ai-usage${period}`)).status()).toBe(404);
    return;
  }

  // A real response is held after the read finished on the server. It must not
  // appear when B is current, even if the transport resolves it late.
  const waiting = deferred();
  const deliver = deferred();
  const delivered = deferred();
  const delayedUrl = new RegExp(`/businesses/${fixture.a}/ai-usage\\?`);
  await page.route(delayedUrl, async route => {
    const response = await route.fetch();
    expect(response.status()).toBe(200);
    waiting.resolve();
    await deliver.promise;
    try { await route.fulfill({ response }); }
    catch (error) { if (!String(error).includes('Route is already handled')) throw error; }
    finally { delivered.resolve(); }
  }, { times: 1 });
  await overview.getByRole('button', { name: 'Обновить обзор' }).click();
  await waiting.promise;
  await choose('Студия Б', 90);
  deliver.resolve();
  await delivered.promise;
  await expect(overview).not.toContainText(current.release);
  await expect(usage).toContainText('За этот период подтверждённых вызовов нет.');

  const unavailableUrl = new RegExp(`/businesses/${fixture.b}/ai-usage\\?`);
  await page.route(unavailableUrl, route => route.fulfill({status: 503, json: {error: {code: 'UNAVAILABLE'}}}), {times: 1});
  await overview.getByRole('button', { name: 'Обновить обзор' }).click();
  await expect(usage).toContainText('Сведения об использовании ИИ недоступны.');
  await expect(usage).not.toContainText('За этот период подтверждённых вызовов нет.');
  const query = '?' + new URLSearchParams({from: fixture.period.from, to: fixture.period.to});
  const foreign = `/api/v1/workspaces/${fixture.foreignWorkspace}/businesses/${fixture.foreignBusiness}/ai-usage`;
  expect((await page.request.get(foreign + query)).status()).toBe(403);
  expect((await page.request.get(`${path}/${fixture.foreignBusiness}/ai-usage${query}`)).status()).toBe(404);
  await helper('revoke');
  expect((await page.request.get(`${path}/${fixture.b}/ai-usage${query}`)).status()).toBe(403);
  await overview.getByRole('button', { name: 'Обновить обзор' }).click();
  await expect(overview).toHaveCount(0);
  await expect(editor).toHaveCount(0);
  expect(browserWrites).toHaveLength(2);
  console.log('U3 scope', JSON.stringify({ lastCheck: fixture.lastCheck, foreignWorkspace: 403, foreignBusiness: 404, revokedOwner: 403, staleResponseVisible: false, browserWrites }));
});

type UsageEvidence = {
  total: number[];
  vision: number[];
  embedding: number[];
};

const received: UsageEvidence = { total: [2, 2, 0, 0], vision: [1, 1, 0, 0], embedding: [1, 1, 0, 0] };
const rejected: UsageEvidence = { total: [0, 0, 0, 2], vision: [0, 0, 0, 1], embedding: [0, 0, 0, 1] };
const controls: UsageEvidence = { total: [0, 0, 1, 2], vision: [0, 0, 1, 1], embedding: [0, 0, 0, 1] };

async function checkRecordedUsage(page: Page, revision: 'R1' | 'R2') {
  test.skip(!fixtureFile || !passwordFile || baseline, `requires the prepared PostgreSQL ${revision} fixture`);
  test.setTimeout(60_000);
  const fixture = JSON.parse(readFileSync(fixtureFile!, 'utf8')) as {
    workspace: string; a: string; b: string; login: string; period: UsagePeriod;
  };
  const overview = page.getByRole('region', { name: 'Обзор бизнеса' });
  const usage = overview.getByRole('region', { name: 'Использование ИИ' });
  const from = fixture.period.from.slice(0, 16);
  const to = fixture.period.to.slice(0, 16);
  const writes: string[] = [];
  page.on('request', request => {
    const path = new URL(request.url()).pathname;
    if (path.startsWith(`/api/v1/workspaces/${fixture.workspace}/`) && request.method() !== 'GET') {
      writes.push(`${request.method()} ${path}`);
    }
  });

  async function choose(label: 'A' | 'A2') {
    await page.getByRole('button').filter({ has: page.getByText(label, { exact: true }) }).click();
    await expect(overview.getByRole('heading', { name: `Обзор бизнеса · ${label}`, exact: true })).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize()!.width);
  }

  async function readUsage(stage: string, business: string, expected: UsageEvidence, refresh = false) {
    if (!refresh) {
      await usage.getByLabel('Начало периода (UTC)').fill(from);
      await usage.getByLabel('Конец периода (UTC)').fill(to);
    }
    const path = `/api/v1/workspaces/${fixture.workspace}/businesses/${business}/ai-usage`;
    const pending = page.waitForResponse(response => {
      const { pathname, searchParams } = new URL(response.url());
      return pathname === path && searchParams.get('from')?.startsWith(from) === true
        && searchParams.get('to')?.startsWith(to) === true;
    });
    const action = refresh ? overview.getByRole('button', { name: 'Обновить обзор' })
      : usage.getByRole('button', { name: 'Показать использование' });
    await action.click();
    const response = await pending;
    expect(response.status()).toBe(200);
    const result = await response.json() as OwnerUsage;
    expect(result.business_id).toBe(business);
    await expect(usage.locator('time').last()).toHaveAttribute('datetime', result.generated_at);
    const actual = [result.observed_calls, result.unknown_cost_calls,
      result.pending_reservations, result.unverified_attempts];
    const visible = await usage.locator('dl dd').allTextContents();
    const costs = await usage.getByRole('list', { name: 'Стоимость вызовов' }).count();
    const empty = await usage.getByText('За этот период подтверждённых вызовов нет.').isVisible();
    const coverage = result.coverage.map(part => [part.kind, part.observed_calls, part.unknown_cost_calls,
      part.pending_reservations, part.unverified_attempts]);
    const details = usage.locator('details');
    if (await details.getAttribute('open') === null) await details.getByText('Покрытие сводки').click();
    const visibleCoverage = await details.getByRole('listitem').allTextContents();
    console.log(`${revision} OWNER`, JSON.stringify({ stage, viewport: page.viewportSize(), business, period: result.period,
      status: response.status(), actual, visible, costs: result.costs.length, visibleCosts: costs, empty, coverage,
      visibleCoverage }));
    expect.soft(actual, stage).toEqual(expected.total);
    expect.soft(visible, stage).toEqual(expected.total.map(String));
    expect.soft([result.costs.length, costs], stage).toEqual([0, 0]);
    expect.soft(empty, stage).toBe(expected.total[0] === 0);
    expect.soft(coverage, stage).toEqual([['DIALOGUE', 0, 0, 0, 0],
      ['VISION', ...expected.vision], ['EMBEDDING', ...expected.embedding]]);
    for (const [label, numbers] of [['Анализ изображений', expected.vision], ['Эмбеддинги', expected.embedding]] as const) {
      const [calls, unknown, reserved, unverified] = numbers;
      const summary = `${label} · вызовов ${calls} · без известной стоимости ${unknown}`
        + ` · резервов ${reserved} · без подтверждения ${unverified}`;
      await expect.soft(details.getByText(summary, { exact: true })).toBeVisible({ timeout: 1_000 });
    }
  }

  async function repeatReads(label: 'A' | 'A2', business: string, prefix: string, expected: UsageEvidence) {
    await choose(label);
    await readUsage(`${prefix}initial`, business, expected);
    await readUsage(`${prefix}refresh`, business, expected, true);
    await page.reload();
    await choose(label);
    await readUsage(`${prefix}reload`, business, expected);
  }

  await page.goto('/');
  await page.getByLabel('Логин').fill(fixture.login);
  await page.getByLabel('Пароль').fill(readFileSync(passwordFile!, 'utf8'));
  await page.getByRole('button', { name: 'Войти', exact: true }).click();
  await repeatReads('A', fixture.a, revision === 'R2' ? 'accepted-' : '', received);
  if (revision === 'R2') {
    await repeatReads('A2', fixture.b, 'rejected-', rejected);
  } else {
    await choose('A2');
    await readUsage('controls', fixture.b, controls);
  }
  expect(writes).toEqual([]);
}

test('R1 counts received model responses with unknown costs @narrow', async ({ page }) => {
  await checkRecordedUsage(page, 'R1');
});

test('R2 counts only responses with validated usage or independent evidence @narrow', async ({ page }) => {
  await checkRecordedUsage(page, 'R2');
});
