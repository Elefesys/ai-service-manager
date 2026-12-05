import {readFileSync, writeFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {expect, test, type Page} from '@playwright/test';
import type {ApprovalCard, EscalationPage, EscalationView} from '../src/escalation-api';

const fixturePath = process.env.ASM_BROWSER_M9_OWNER_FIXTURE_FILE;
const passwordPath = process.env.ASM_BROWSER_PASSWORD_FILE;

async function observeQueue(page: Page, workspace: string, escalation: string) {
  const queuePath = `/api/v1/workspaces/${workspace}/escalations?status=PENDING`;
  const loaded = await page.request.get(new URL(queuePath, page.url()).href);
  expect(loaded.status()).toBe(200);
  const pending = await loaded.json() as {items: {escalation_id: string}[]};
  const queue = page.getByRole('region', {name: 'Запросы владельцу'});
  const linkedInQueue = pending.items.some(item => item.escalation_id === escalation);
  if (!linkedInQueue) {
    const queueText = await queue.getByText('Запросов с этим статусом нет.').textContent();
    return {queueText, waitText: null, saveEnabled: false, linkedInQueue};
  }
  const row = queue.getByTestId(`escalation-${escalation}`);
  const queueText = await row.getByText('Требуется решение владельца').textContent();
  await row.click();
  const detail = queue.getByRole('region', {name: 'Карточка запроса'});
  const waitText = await detail.getByText('Ожидается решение владельца', {exact: true}).textContent();
  const saveEnabled = await detail.getByRole('button', {name: 'Сохранить внутренний ответ'}).isEnabled();
  return {queueText, waitText, saveEnabled, linkedInQueue};
}

test('M9.2B @narrow — напоминание открывает решение по нужной работе', async ({page}, info) => {
  test.skip(!fixturePath || !passwordPath, 'Requires the PostgreSQL M9.2B owner decision fixture');
  const {login, flower, bird, legacyEscalation} = JSON.parse(readFileSync(fixturePath!, 'utf8')) as {
    login: string;
    flower: ApprovalCard;
    bird: ApprovalCard;
    legacyEscalation?: string;
  };
  test.skip(Boolean(legacyEscalation), 'Requires the live approval fixture');
  const scope = `/api/v1/workspaces/${flower.workspace_id}/businesses/${flower.business_id}`;
  const flowerPath = `${scope}/intake/conversations/${flower.conversation_id}`
    + `/service-requests/${flower.request_id}/approvals/${flower.approval_id}`;
  const panel = page.getByRole('region', {name: 'Решения по заявкам'});
  const row = panel.getByTestId(`approval-${flower.approval_id}`);
  const adjacent = panel.getByTestId(`approval-${bird.approval_id}`);
  const detail = panel.getByTestId(`approval-detail-${flower.approval_id}`);
  const history = detail.getByRole('region', {name: 'Внутренние напоминания'});
  const escalationQueue = page.getByRole('region', {name: 'Запросы владельцу'});
  const linkedRow = escalationQueue.getByTestId(`escalation-${flower.related_escalation_id}`);

  async function queue() {
    await expect(page.getByText('ACTIVE SESSION', {exact: true})).toBeVisible();
    const workspace = page.getByLabel('Workspace', {exact: true});
    if (await workspace.inputValue() !== flower.workspace_id) await workspace.selectOption(flower.workspace_id);
    await expect(row).toContainText(/20\s*(mm|мм)/);
    await expect(adjacent).toContainText(/21\s*(mm|мм)/);
    await expect(adjacent).toContainText('Ожидает решения мастера');
    await expect(adjacent.getByText('Напоминание мастеру')).toHaveCount(0);
    if (flower.related_escalation_id) {
      await expect(page.getByTestId(`escalation-${flower.related_escalation_id}`)).toHaveCount(0);
    }
  }

  async function openFlower() {
    const response = page.waitForResponse(item =>
      item.request().method() === 'GET' && new URL(item.url()).pathname === flowerPath);
    await row.click();
    const loaded = await response;
    expect(loaded.status()).toBe(200);
    const card: ApprovalCard = await loaded.json();
    expect(card.approval_id).toBe(flower.approval_id);
    expect(card.request_id).toBe(flower.request_id);
    expect(card.request_revision).toBe(flower.request_revision);
    expect(card.expires_at).toBe(flower.expires_at);
    expect(card.assignee_user_account_id).toBe(flower.assignee_user_account_id);
    expect(card.wait_reminders).toEqual(flower.wait_reminders);
    await expect(detail).toBeVisible();
    await expect(detail.getByText(/^Ревизия .* срок /)).toBeVisible();
    await expect(detail.getByText('Ответственный мастер', {exact: true})).toBeVisible();
    await expect(detail.getByText('Вы', {exact: true})).toBeVisible();
    await expect(history.getByRole('listitem')).toHaveCount(1);
    return card;
  }

  await page.goto('/');
  await page.getByLabel('Логин', {exact: true}).fill(login);
  await page.getByLabel('Пароль', {exact: true}).fill(readFileSync(passwordPath!, 'utf8'));
  await page.getByRole('button', {name: 'Войти', exact: true}).click();
  await queue();
  const reminder = row.getByTestId(`owner-wait-${flower.approval_id}`);
  await expect(reminder).toContainText('Напоминание мастеру');
  await expect(panel.getByTestId(/^owner-wait-/)).toHaveCount(1);
  const reminderText = await reminder.innerText();
  await expect(detail).toHaveCount(0);
  const opened = await openFlower();
  const reason = flower.basis.question ?? 'Нужно определить цену и длительность';
  await expect(detail.getByText(reason, {exact: true})).toBeVisible();
  await detail.getByRole('link', {name: 'Исходная реплика заявки'}).click();
  const source = detail.getByTestId(`approval-source-${flower.basis.intent_source.message_id}`);
  await expect(source).toBeVisible();
  expect(opened.status).toBe('PENDING');

  await detail.getByLabel('Цена, ₽').fill('3950,01');
  await detail.getByLabel('Длительность следующего сеанса, мин').fill('75');
  const submit = page.waitForResponse(item =>
    item.request().method() === 'POST' && new URL(item.url()).pathname === flowerPath);
  await detail.getByRole('button', {name: 'Подтвердить условия'}).click();
  const response = await submit;
  expect(response.status()).toBe(200);
  const decided: ApprovalCard = await response.json();
  expect(decided.decision?.terms?.amount_minor).toBe(395001);
  expect(decided.decision?.terms?.occupied_minutes).toBe(75);
  expect(decided.wait_reminders).toEqual(opened.wait_reminders);
  await expect(detail.getByText('Условия подтверждены', {exact: true})).toBeVisible();
  await expect(panel.getByTestId(/^owner-wait-/)).toHaveCount(0);

  await page.reload();
  await queue();
  const after = await openFlower();
  expect(after.status).toBe('APPROVED');
  expect(after.decision?.decision_id).toBe(decided.decision?.decision_id);
  const terms = detail.getByRole('region', {name: 'Подтверждённые условия'});
  await expect(terms.getByText(/3\s*950,01\s*₽/)).toBeVisible();
  await expect(terms.getByText(/75 мин/)).toBeVisible();
  await expect(panel.getByTestId(/^owner-wait-/)).toHaveCount(0);

  let withdrawal = null;
  if (flower.related_escalation_id) {
    const withdraw = page.waitForResponse(item =>
      item.request().method() === 'POST' && new URL(item.url()).pathname === flowerPath);
    await detail.getByRole('button', {name: 'Отозвать подтверждение'}).click();
    const revokedResponse = await withdraw;
    expect(revokedResponse.status()).toBe(200);
    const revoked: ApprovalCard = await revokedResponse.json();
    expect(revoked.status).toBe('REVOKED');
    expect(revoked.wait_reminders).toEqual(after.wait_reminders);

    await page.reload();
    await expect(adjacent).toContainText('Ожидает решения мастера');
    await expect(row).toHaveCount(0);
    const birdText = await adjacent.innerText();
    withdrawal = {status: revoked.status, ...await observeQueue(page, flower.workspace_id, flower.related_escalation_id), birdText};
  }

  const result = JSON.stringify({
    project: info.project.name, viewport: page.viewportSize(), reminderText, reason,
    openedPath: flowerPath, approval: flower.approval_id, bird: bird.approval_id,
    relatedEscalation: flower.related_escalation_id, source: flower.basis.intent_source.message_id,
    assignee: flower.assignee_user_account_id, expiresAt: flower.expires_at,
    marks: after.wait_reminders.length, decision: after.decision?.decision_id,
    terms: after.decision?.terms, withdrawal,
  }, null, 2);
  const report = `m9-2b-${flower.related_escalation_id ? 'm3' : 'm6'}-${info.project.name}.json`;
  if (process.env.ASM_BROWSER_REPORT_DIR) {
    writeFileSync(resolve(process.env.ASM_BROWSER_REPORT_DIR, report), result + '\n');
  }
  await info.attach(report, {body: result, contentType: 'application/json'});
  if (withdrawal) {
    expect(withdrawal).toMatchObject({
      queueText: 'Запросов с этим статусом нет.', waitText: null, saveEnabled: false, linkedInQueue: false,
    });
    await expect(linkedRow).toHaveCount(0);
    await escalationQueue.getByLabel('Сохранённый статус').selectOption('ALL');
    await expect(linkedRow).toContainText('Решение по заявке');
    await linkedRow.click();
    const archived = escalationQueue.getByRole('region', {name: 'Карточка запроса'});
    await expect(archived.getByText('Актуального ожидания нет')).toBeVisible();
    await expect(archived.getByRole('button', {name: 'Сохранить внутренний ответ'})).toHaveCount(0);
  }
});

test('M9.2B-R2 @narrow — отзыв на 0047 остаётся в истории после обновления', async ({page}, info) => {
  test.skip(!fixturePath || !passwordPath, 'Requires the PostgreSQL M9.2B upgrade fixture');
  const {login, flower, bird, legacyEscalation, answeredUpgrade} = JSON.parse(readFileSync(fixturePath!, 'utf8')) as {
    login: string;
    flower: ApprovalCard;
    bird: ApprovalCard;
    legacyEscalation?: string;
    answeredUpgrade?: boolean;
  };
  test.skip(!legacyEscalation || answeredUpgrade === true, 'Requires the withdrawn approval from 0047');
  const queue = page.getByRole('region', {name: 'Запросы владельцу'});
  const linked = queue.getByTestId(`escalation-${legacyEscalation}`);
  const panel = page.getByRole('region', {name: 'Решения по заявкам'});
  const adjacent = panel.getByTestId(`approval-${bird.approval_id}`);

  await page.goto('/');
  await page.getByLabel('Логин', {exact: true}).fill(login);
  await page.getByLabel('Пароль', {exact: true}).fill(readFileSync(passwordPath!, 'utf8'));
  await page.getByRole('button', {name: 'Войти', exact: true}).click();
  await expect(page.getByText('ACTIVE SESSION', {exact: true})).toBeVisible();
  const workspace = page.getByLabel('Workspace', {exact: true});
  if (await workspace.inputValue() !== flower.workspace_id) await workspace.selectOption(flower.workspace_id);
  await expect(adjacent).toContainText('Ожидает решения мастера');

  await page.reload();
  await expect(adjacent).toContainText(/21\s*(mm|мм)/);
  await expect(adjacent).toContainText('Ожидает решения мастера');
  await expect(panel.getByTestId(`approval-${flower.approval_id}`)).toHaveCount(0);
  const birdText = await adjacent.innerText();
  const observed = await observeQueue(page, flower.workspace_id, legacyEscalation!);
  let historyText = null;
  if (!observed.linkedInQueue) {
    await expect(linked).toHaveCount(0);
    await queue.getByLabel('Сохранённый статус').selectOption('ALL');
    await expect(linked).toContainText('Решение по заявке');
    await linked.click();
    const archive = queue.getByRole('region', {name: 'Карточка запроса'});
    historyText = await archive.getByText('Актуального ожидания нет').textContent();
    await expect(archive.getByRole('button', {name: 'Сохранить внутренний ответ'})).toHaveCount(0);
  }
  const result = JSON.stringify({
    project: info.project.name, viewport: page.viewportSize(), approval: flower.approval_id,
    escalation: legacyEscalation, bird: bird.approval_id, birdExpiry: bird.expires_at,
    ...observed, birdText, historyText,
  }, null, 2);
  const report = `m9-2b-upgrade-${info.project.name}.json`;
  if (process.env.ASM_BROWSER_REPORT_DIR) {
    writeFileSync(resolve(process.env.ASM_BROWSER_REPORT_DIR, report), result + '\n');
  }
  await info.attach(report, {body: result, contentType: 'application/json'});
  expect(observed).toEqual({
    queueText: 'Запросов с этим статусом нет.', waitText: null, saveEnabled: false, linkedInQueue: false,
  });
  expect(historyText).toBe('Актуального ожидания нет');
});

test('M9.2B-R3 @narrow — подтверждённая работа сохраняет историю после обновления', async ({page}, info) => {
  test.skip(!fixturePath || !passwordPath, 'Requires the PostgreSQL M9.2B upgrade fixture');
  const {login, flower, bird, legacyEscalation, answeredUpgrade} = JSON.parse(readFileSync(fixturePath!, 'utf8')) as {
    login: string;
    flower: ApprovalCard;
    bird: ApprovalCard;
    legacyEscalation?: string;
    answeredUpgrade?: boolean;
  };
  test.skip(!legacyEscalation || !answeredUpgrade, 'Requires the answered approval from 0047');
  const panel = page.getByRole('region', {name: 'Решения по заявкам'});
  const row = panel.getByTestId(`approval-${flower.approval_id}`);
  const adjacent = panel.getByTestId(`approval-${bird.approval_id}`);
  const detail = panel.getByTestId(`approval-detail-${flower.approval_id}`);
  const history = detail.getByRole('region', {name: 'Внутренние напоминания'});
  const terms = detail.getByRole('region', {name: 'Подтверждённые условия'});

  await page.goto('/');
  await page.getByLabel('Логин', {exact: true}).fill(login);
  await page.getByLabel('Пароль', {exact: true}).fill(readFileSync(passwordPath!, 'utf8'));
  await page.getByRole('button', {name: 'Войти', exact: true}).click();
  await expect(page.getByText('ACTIVE SESSION', {exact: true})).toBeVisible();
  const workspace = page.getByLabel('Workspace', {exact: true});
  if (await workspace.inputValue() !== flower.workspace_id) await workspace.selectOption(flower.workspace_id);
  await expect(row).toContainText('Условия подтверждены');

  await page.reload();
  await expect(adjacent).toContainText(/21\s*(mm|мм)/);
  await expect(adjacent).toContainText('Ожидает решения мастера');
  await expect(adjacent.getByText('Напоминание мастеру')).toHaveCount(0);
  await expect(row).toContainText(/20\s*(mm|мм)/);
  await expect(detail).toHaveCount(0);
  await row.click();
  await expect(detail.getByRole('status')).toHaveText('Условия подтверждены');
  await expect(detail.getByText(flower.decision!.decision_id, {exact: true})).toBeVisible();
  await expect(terms).toContainText(/3\s*950,01\s*₽/);
  await expect(terms).toContainText('75 мин');

  const api = `${new URL(page.url()).origin}/api/v1/workspaces/${flower.workspace_id}/escalations`;
  const queueResponse = await page.request.get(`${api}?status=PENDING`);
  const m3Response = await page.request.get(`${api}/${legacyEscalation}`);
  expect(queueResponse.status()).toBe(200);
  expect(m3Response.status()).toBe(200);
  const queue: EscalationPage = await queueResponse.json();
  const m3: EscalationView = await m3Response.json();
  const linkedInQueue = queue.items.some(item => item.escalation_id === legacyEscalation);
  const m3Marks = m3.reminders.flatMap(mark => mark.recorded_at ? [mark.recorded_at] : []);
  const historyText = await history.getByRole('listitem').allInnerTexts();
  const result = JSON.stringify({
    project: info.project.name, viewport: page.viewportSize(), approval: flower.approval_id,
    decision: flower.decision!.decision_id, escalation: legacyEscalation, linkedInQueue, m3Marks,
    statusText: await detail.getByRole('status').textContent(), terms: await terms.innerText(),
    historyText, bird: bird.approval_id, birdExpiry: bird.expires_at, birdText: await adjacent.innerText(),
  }, null, 2);
  const report = `m9-2b-r3-${info.project.name}.json`;
  if (process.env.ASM_BROWSER_REPORT_DIR) {
    writeFileSync(resolve(process.env.ASM_BROWSER_REPORT_DIR, report), result + '\n');
  }
  await info.attach(report, {body: result, contentType: 'application/json'});
  await expect(history.getByRole('listitem')).toHaveCount(1, {timeout: 1000});
  await expect(history.getByRole('listitem')).toHaveText(/Напоминание записано .* · по связанному обращению/);
  expect(m3Marks).toHaveLength(1);
  expect(linkedInQueue).toBe(false);
});
