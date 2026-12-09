import {execFileSync} from 'node:child_process';
import {readFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import {expect, test, type Page} from '@playwright/test';

const fixturePath = process.env.ASM_BROWSER_U5_FIXTURE;
const ownerSecret = process.env.ASM_BROWSER_U5_OWNER_PASSWORD_FILE;
const opsSecret = process.env.ASM_BROWSER_U5_OPS_PASSWORD_FILE;
const python = process.env.ASM_BROWSER_U5_PYTHON;
const revokeFixture = fileURLToPath(new URL('../../tests/m10_platform_ops_fixtures.py', import.meta.url));
test.skip(!fixturePath || !ownerSecret || !opsSecret || !python, 'Requires the isolated U5 PostgreSQL fixture');
test.use({timezoneId: 'Asia/Novosibirsk'});

type Fixture = {
  workspace: string; operator: string;
  workspaceLabel: string; neighborLabel: string; businessName: string; ownerLogin: string; operatorLogin: string;
  request: string; otherRequest: string; conversation: string; ownerURL: string; otherOwnerURL: string;
  markers: string[]; reason: string;
};
type Grant = {id: string; issued_at: string; expires_at: string; operator_login: string; scope: string};

async function login(page: Page, path: string, user: string, passwordFile: string, button: string) {
  await page.goto(path);
  await page.getByLabel('Логин', {exact: true}).fill(user);
  await page.getByLabel('Пароль', {exact: true}).fill(readFileSync(passwordFile, 'utf8'));
  await page.getByRole('button', {name: button, exact: true}).click();
}

async function ownerGrantControls(page: Page, fixture: Fixture) {
  const business = page.getByRole('button', {name: fixture.businessName, exact: false});
  await business.click();
  await page.getByRole('region', {name: 'Диалоги', exact: true})
    .getByTestId('conversation-' + fixture.conversation).click();
  const work = page.getByRole('region', {name: 'Работа клиента', exact: true});
  const picker = page.getByRole('region', {name: 'Работы клиента', exact: true})
    .getByLabel('Сохранённая заявка');
  await expect(picker).toBeVisible();
  if (await picker.inputValue() !== fixture.request) await picker.selectOption(fixture.request);
  await expect(work.getByTestId('service-request-revision')).toHaveText('2');
  const controls = work.getByRole('region', {name: 'Доступ поддержки'});
  await controls.getByRole('button', {name: 'Доступ поддержки', exact: true}).click();
  return controls;
}

function received(page: Page, path: string, method: 'GET' | 'POST') {
  return page.waitForResponse(response => new URL(response.url()).pathname === path &&
    response.request().method() === method);
}

async function confirmAccess(page: Page, fixture: Fixture, minutes: number) {
  const controls = page.getByRole('region', {name: 'Доступ поддержки'});
  await controls.getByLabel('Логин сотрудника').fill(fixture.operatorLogin);
  await controls.getByRole('button', {name: 'Найти сотрудника'}).click();
  await expect(controls.getByText('сможет проверить состояние и редакцию этой заявки.', {exact: false})).toBeVisible();
  await controls.getByLabel('Причина доступа').fill(fixture.reason);
  await controls.getByLabel('Срок доступа, минут').fill(String(minutes));
  const saved = received(page, fixture.ownerURL, 'POST');
  await controls.getByRole('button', {name: 'Подтвердить доступ'}).click();
  const response = await saved;
  expect(response.status()).toBe(200);
  const grant: Grant = await response.json();
  expect(Date.parse(grant.expires_at) - Date.parse(grant.issued_at)).toBe(minutes * 60_000);
  expect(grant.operator_login).toBe(fixture.operatorLogin);
  expect(grant.scope).toBe('REQUEST_REVISION_READ');
  return grant;
}

async function openOpsWorkspace(page: Page, label: string) {
  await page.getByRole('region', {name: 'Рабочие пространства'})
    .getByRole('button', {name: new RegExp(label)}).click();
  await page.getByRole('button', {name: 'Разрешённые заявки'}).click();
  return page.getByRole('region', {name: 'Доступ поддержки'});
}

function deferred() {
  let release!: () => void;
  const ready = new Promise<void>(resolve => {release = resolve;});
  return {ready, release};
}

async function holdRead(page: Page, path: string) {
  const arrived = deferred();
  const release = deferred();
  const finished = deferred();
  let status = 0;
  await page.route(url => url.pathname === path, async route => {
    try {
      const saved = await route.fetch();
      status = saved.status();
      arrived.release();
      await release.ready;
      await route.fulfill({response: saved});
    } catch {
      // A new read or selection can abort this previously authorized response.
    } finally {
      arrived.release();
      finished.release();
    }
  }, {times: 1});
  return {
    async wait() { await arrived.ready; expect(status).toBe(200); },
    async finish() { release.release(); await finished.ready; },
  };
}

test('@narrow U5 shows owner revocation, expiry, and loss of the operator assignment', async ({browser, baseURL}, info) => {
  test.setTimeout(105_000);
  const f: Fixture = JSON.parse(readFileSync(fixturePath!, 'utf8'));
  const viewport = info.project.name === 'chromium-narrow'
    ? {width: 393, height: 727} : {width: 1280, height: 720};
  const {isMobile, hasTouch, deviceScaleFactor} = info.project.use;
  const options = {isMobile, hasTouch, deviceScaleFactor, viewport, baseURL, timezoneId: 'Asia/Novosibirsk'};
  const ownerContext = await browser.newContext(options);
  const opsContext = await browser.newContext(options);
  try {
    const owner = await ownerContext.newPage();
    const ops = await opsContext.newPage();
    await login(owner, '/', f.ownerLogin, ownerSecret!, 'Войти');
    await ownerGrantControls(owner, f);
    await login(ops, '/ops/', f.operatorLogin, opsSecret!, 'Войти в Platform Ops');
    const controls = await openOpsWorkspace(ops, f.workspaceLabel);
    const card = controls.getByRole('region', {name: 'Сведения о заявке'});
    const item = controls.getByRole('button', {name: 'Заявка #' + f.request.slice(-12)});
    const refresh = controls.getByRole('button', {name: 'Обновить разрешения'});
    const read = controls.getByRole('button', {name: 'Проверить доступ', exact: true});
    await expect(controls.getByText('Нет действующих разрешений.')).toBeVisible();

    async function open(grant: Grant) {
      const path = f.ownerURL.replace('/api/v1/', '/api/v1/ops/') + '/' + grant.id;
      await refresh.click();
      const accepted = received(ops, path, 'GET');
      await item.click();
      const response = await accepted;
      expect(response.status()).toBe(200);
      expect(await response.json()).toEqual({request_id: f.request, state: 'DRAFT', revision: '2'});
      await expect(card.getByText('DRAFT', {exact: true})).toBeVisible();
      await expect(card.getByText('2', {exact: true})).toBeVisible();
      await expect(controls.getByRole('button', {name: 'Заявка #' + f.otherRequest.slice(-12)})).toHaveCount(0);
      for (const marker of f.markers) await expect(ops.locator('main')).not.toContainText(marker);
      return path;
    }

    async function expectClosed(path: string) {
      const blocked = received(ops, path, 'GET');
      await read.click();
      expect((await blocked).status()).toBe(403);
      await expect(controls.getByRole('alert')).toHaveText('Доступ к заявке закрыт.');
      await expect(card).toHaveCount(0);
    }

    async function reloadClosed(path: string) {
      await ops.reload();
      await openOpsWorkspace(ops, f.workspaceLabel);
      await expect(controls.getByText('Нет действующих разрешений.')).toBeVisible();
      await expect(card).toHaveCount(0);
      expect((await ops.request.get(path)).status()).toBe(403);
    }

    const revokeGrant = await confirmAccess(owner, f, 15);
    const originalPath = await open(revokeGrant);
    const other = f.otherOwnerURL.replace('/api/v1/', '/api/v1/ops/') + '/' + revokeGrant.id;
    expect((await ops.request.get(other)).status()).toBe(403);
    expect((await owner.request.get(originalPath)).status()).toBe(403);

    const switching = await holdRead(ops, originalPath);
    try {
      await read.click();
      await switching.wait();
      await openOpsWorkspace(ops, f.neighborLabel);
      await expect(controls.getByText('Нет действующих разрешений.')).toBeVisible();
    } finally { await switching.finish(); }
    await expect(card).toHaveCount(0);
    await openOpsWorkspace(ops, f.workspaceLabel);
    await open(revokeGrant);

    await owner.reload();
    const ownerControls = await ownerGrantControls(owner, f);
    const granted = ownerControls.getByRole('list', {name: 'Выданные разрешения'});
    await expect(granted).toContainText(f.operatorLogin);
    await expect(granted).toContainText(f.reason);
    await expect(granted.locator('time')).toHaveAttribute('datetime', revokeGrant.expires_at);
    const revoking = await holdRead(ops, originalPath);
    try {
      await read.click();
      await revoking.wait();
      const revoked = received(owner, f.ownerURL + '/' + revokeGrant.id + '/revoke', 'POST');
      await granted.getByRole('button', {name: 'Отозвать доступ'}).click();
      expect((await revoked).status()).toBe(200);
      await expect(granted).toContainText('Отозван');
      await expectClosed(originalPath);
    } finally { await revoking.finish(); }
    await expect(card).toHaveCount(0);
    await reloadClosed(originalPath);

    const expiryGrant = await confirmAccess(owner, f, 1);
    expect(expiryGrant.id).not.toBe(revokeGrant.id);
    const expiryPath = await open(expiryGrant);
    // The application and PostgreSQL use the real clock. No fixture revokes or rewrites this grant.
    await new Promise(resolve => setTimeout(resolve, Math.max(0, Date.parse(expiryGrant.expires_at) - Date.now() + 150)));
    await expectClosed(expiryPath);
    await reloadClosed(expiryPath);
    await owner.reload();
    const expired = await ownerGrantControls(owner, f);
    await expect(expired.getByRole('list', {name: 'Выданные разрешения'})).toContainText('Истёк');
    await expect(expired.getByRole('list', {name: 'Выданные разрешения'})).toContainText('Отозван');

    const roleGrant = await confirmAccess(owner, f, 15);
    const rolePath = await open(roleGrant);
    await expect(expired.getByRole('listitem').filter({hasText: 'Действует'}).locator('time'))
      .toHaveAttribute('datetime', roleGrant.expires_at);
    execFileSync(python!, [revokeFixture, 'revoke', f.operator], {stdio: 'pipe'});
    const directory = `/api/v1/ops/workspaces/${f.workspace}/support-access`;
    expect((await ops.request.get(directory)).status()).toBe(403);
    expect((await ops.request.get(rolePath)).status()).toBe(403);
    await ops.reload();
    await expect(card).toHaveCount(0);
    await owner.reload();
    const afterRole = await ownerGrantControls(owner, f);
    const list = afterRole.getByRole('list', {name: 'Выданные разрешения'});
    const inactive = list.getByRole('listitem').filter({hasText: 'Доступ сотрудника прекращён'});
    await expect(inactive).toContainText(f.operatorLogin);
    await expect(inactive.locator('time')).toHaveAttribute('datetime', roleGrant.expires_at);
    await expect(list.getByRole('listitem').filter({hasText: 'Действует'})).toHaveCount(0);
    await expect(list).toContainText('Отозван');
    await expect(list).toContainText('Истёк');
    const fresh = await owner.request.get(f.ownerURL);
    expect(fresh.status()).toBe(200);
    const grants: {items: (Grant & {status: string; revoked_at: string | null})[]} = await fresh.json();
    expect(grants.items.find(item => item.id === roleGrant.id))
      .toMatchObject({id: roleGrant.id, expires_at: roleGrant.expires_at, status: 'ROLE_INACTIVE', revoked_at: null});

    expect(ops.viewportSize()).toEqual(viewport);
    expect(owner.viewportSize()).toEqual(viewport);
    expect(await ops.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(viewport.width);
    expect(await afterRole.evaluate(el => el.scrollWidth)).toBeLessThanOrEqual(viewport.width);
    console.info('U5', info.project.name, viewport, '15 min issued; DRAFT / revision 2; other request 403; revoke and natural expiry 403; late response ignored; reload closed');
    console.info('U5 R1', info.project.name, viewport, 'Ops 403; OWNER after reload ROLE_INACTIVE; original ID and expiry retained', roleGrant.id, roleGrant.expires_at);
  } finally {
    await ownerContext.close();
    await opsContext.close();
  }
});
