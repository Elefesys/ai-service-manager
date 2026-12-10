import {readFileSync} from 'node:fs';
import {expect, test, type Page} from '@playwright/test';

type Fixture = {
  kind: 'queue' | 'payment';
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
  await incidents(page).getByRole('button', {name: 'Платёж #' + suffix(f.payment!), exact: true}).click();
  await expect(card(page).getByRole('region', {name: 'Метаданные платёжной сверки'})).toBeVisible();
  const confirmed = await confirm(page, 'Resync', f.payment!);
  expect(confirmed.body).toMatchObject({status: 'COMPLETED', reason_code: 'PAYMENT_CONFIRMED', target_id: f.payment});
  expect(confirmed.body.result_id).toBeTruthy();
  expect(await checkResult(page, 'resync', f.payment!)).toEqual(confirmed);
  await privateAndResponsive(page);
  console.info('U7 payment', info.project.name, page.viewportSize(), 'selected Resync completed; same command receipt after repeat.');
});
