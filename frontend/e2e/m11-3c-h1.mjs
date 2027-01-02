import {readFileSync} from 'node:fs';
import {chromium, expect} from '@playwright/test';

const data = JSON.parse(readFileSync(0, 'utf8'));
const check = expect.configure({timeout: 8_000});
const browser = await chromium.launch();
const region = (page, name) => page.getByRole('region', {name, exact: true});
const button = (page, name) => page.getByRole('button', {name, exact: true});
const emit = row => console.log(JSON.stringify(row));

async function login(path, identity, submit) {
  const context = await browser.newContext({baseURL: data.origin, locale: 'ru-RU', timezoneId: 'Asia/Novosibirsk'});
  await context.route('**/*', route => new URL(route.request().url()).origin === data.origin
    ? route.continue() : route.abort());
  const page = await context.newPage();
  page.setDefaultTimeout(8_000);
  await page.goto(path);
  await page.getByLabel('Логин', {exact: true}).fill(identity.login);
  await page.getByLabel('Пароль', {exact: true}).fill(identity.password);
  await button(page, submit).click();
  return page;
}

async function ownerState(owner, reload) {
  if (reload) await owner.reload();
  const workspace = owner.getByLabel('Workspace', {exact: true});
  await check(workspace).toBeVisible();
  if (await workspace.inputValue() !== data.workspace) await workspace.selectOption(data.workspace);
  const conversation = owner.getByTestId(`conversation-${data.conversation}`);
  if (await conversation.getAttribute('aria-pressed') !== 'true') await conversation.click();
  const history = region(owner, 'История сообщений');
  const message = id => history.getByTestId(`message-${id}`);
  const rows = history.locator('ol.message-list > li');
  await check(rows).toHaveCount(data.message_count);
  await check(message(data.question).locator('.message-text')).toHaveText(data.prompt);
  await check(message(data.question).getByText('Канал принял', {exact: true})).toBeVisible();
  await check(message(data.reply).getByText('Входящее', {exact: true})).toBeVisible();
  await check(message(data.reply).locator('.message-text')).toHaveText('Завтра');
  const answer = message(data.answer);
  await check(answer.locator('.message-text')).toHaveText(data.options_text);
  await check(answer.getByText('Канал принял', {exact: true})).toBeVisible();
  await check(history.getByText(data.followup_text, {exact: true})).toHaveCount(data.followup ? 1 : 0);
  if (data.followup) {
    await check(message(data.followup).locator('.message-text')).toHaveText(data.followup_text);
    await check(message(data.followup).getByText('Канал принял', {exact: true})).toBeVisible();
  }
  emit({cabinet: 'OWNER', ...owner.viewportSize(), reload, conversation: data.conversation,
    question: data.question, reply: data.reply, answer: data.answer, followup: data.followup});
}

async function opsState(ops, reload) {
  if (reload) await ops.reload();
  await check(button(ops, 'Выйти из Platform Ops')).toBeVisible();
  const workspaces = region(ops, 'Рабочие пространства');
  const workspace = workspaces.getByText(data.label, {exact: true}).locator('..');
  await check(workspace).toBeVisible();
  await check(workspace.getByText('Ошибка задания (DEAD)', {exact: true})).toHaveCount(0);
  if (await workspace.getAttribute('aria-pressed') !== 'true') await workspace.click();
  const detail = region(ops, 'Диагностика рабочего пространства');
  await check(detail.getByText(data.workspace, {exact: true})).toBeVisible();
  await check(detail.getByRole('heading', {name: 'Завершились с ошибкой (DEAD) · 0', exact: true})).toBeVisible();
  await check(detail.getByRole('heading', {name: 'Просроченные захваты · 0', exact: true})).toBeVisible();
  const incidents = region(ops, 'Инциденты и восстановление');
  await check(incidents.getByRole('listitem').first()).toBeVisible();
  await check(button(incidents, `Задание #${data.timer.slice(-12)}`)).toHaveCount(0);
  await check.poll(() => ops.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(ops.viewportSize().width);
  emit({cabinet: 'OPS', ...ops.viewportSize(), reload, workspace: data.workspace, timer: data.timer, dead: 0});
}

try {
  const owner = await login('/', data.owner, 'Войти');
  const ops = await login('/ops/', data.operator, 'Войти в Platform Ops');
  for (const viewport of [{width: 1280, height: 720}, {width: 393, height: 727}]) {
    await Promise.all([owner.setViewportSize(viewport), ops.setViewportSize(viewport)]);
    for (const reload of [false, true]) {
      await ownerState(owner, reload);
      await opsState(ops, reload);
    }
  }
} finally {
  await browser.close();
}
