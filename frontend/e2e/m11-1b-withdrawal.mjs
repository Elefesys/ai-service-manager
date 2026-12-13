import {readFileSync} from 'node:fs';
import {chromium, devices, expect} from '@playwright/test';

const fixture = JSON.parse(readFileSync(0, 'utf8'));
const check = expect.configure({timeout: 10_000});
const browser = await chromium.launch();
try {
  for (const [profile, options] of [
    ['desktop', {viewport: {width: 1280, height: 720}}],
    ['narrow', {...devices['Pixel 5'], viewport: {width: 393, height: 727}}],
  ]) {
    const context = await browser.newContext({...options, locale: 'ru-RU'});
    try {
      const page = await context.newPage();
      await page.goto(fixture.origin);
      await page.getByLabel('Логин', {exact: true}).fill(fixture.login);
      await page.getByLabel('Пароль', {exact: true}).fill(fixture.password);
      await page.getByRole('button', {name: 'Войти', exact: true}).click();
      for (const phase of ['initial', 'reload']) {
        if (phase === 'reload') await page.reload();
        await check(page.getByText('ACTIVE SESSION', {exact: true})).toBeVisible();
        expect(page.viewportSize()).toEqual(options.viewport);
        const workspace = page.getByLabel('Workspace', {exact: true});
        if (await workspace.inputValue() !== fixture.workspace) await workspace.selectOption(fixture.workspace);
        await page.getByRole('button', {name: new RegExp(fixture.business)}).click();

        const queue = page.getByRole('region', {name: 'Решения по заявкам', exact: true});
        const card = queue.getByTestId(`approval-${fixture.approval}`);
        await check(card).toContainText('Условия изменились');
        await card.click();
        const detail = queue.getByTestId(`approval-detail-${fixture.approval}`);
        await check(detail).toContainText('Условия изменились');
        await check(detail.getByLabel('Цена, ₽', {exact: true})).toHaveCount(0);
        await check(detail.getByRole('button', {name: 'Подтвердить условия', exact: true})).toHaveCount(0);
        console.log(JSON.stringify({profile, phase, viewport: page.viewportSize(),
          approval: fixture.approval, status: 'STALE', can_resolve: false}));
      }
    } finally {
      await context.close();
    }
  }
} finally {
  await browser.close();
}
