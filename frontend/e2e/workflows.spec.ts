import { expect, test } from '@playwright/test';

test('real backend: manager approves employee leave and employee balance changes', async ({ browser, baseURL }) => {
  const manager = await browser.newContext({ baseURL });
  const employee = await browser.newContext({ baseURL });
  const managerPage = await manager.newPage(), employeePage = await employee.newPage();
  const password = process.env.E2E_PASSWORD;
  if (!password) throw new Error('Set E2E_PASSWORD and provision e2e-manager/e2e-marie in a disposable database.');
  await managerPage.goto('/');
  await managerPage.getByLabel('Identifiant ou email', { exact: true }).fill('e2e-manager');
  await managerPage.getByLabel('Mot de passe', { exact: true }).fill(password);
  await managerPage.getByRole('button', { name: 'Se connecter' }).click();
  await expect(managerPage.getByRole('heading', { name: 'PharmAssist — Tableau de bord RH' })).toBeVisible();
  // The workflow uses a disposable database and restores its prototype fixture.
  const reset = await managerPage.request.post('/api/reset', { headers: { 'X-PharmAssist': '1' } });
  expect(reset.ok()).toBeTruthy();
  await employeePage.goto('/');
  await employeePage.getByLabel('Identifiant ou email', { exact: true }).fill('e2e-marie');
  await employeePage.getByLabel('Mot de passe', { exact: true }).fill(password);
  await employeePage.getByRole('button', { name: 'Se connecter' }).click();
  await expect(employeePage.getByRole('heading', { name: 'Mon espace' })).toBeVisible();
  await employeePage.getByLabel('Date', { exact: true }).fill('2025-03-21');
  await employeePage.getByRole('button', { name: 'Créer la demande' }).click();
  await expect(employeePage.getByRole('status').filter({ hasText: 'Demande créée' })).toBeVisible();
  await managerPage.getByRole('link', { name: 'Absences et congés', exact: true }).click();
  const request = managerPage.locator('article').filter({ hasText: 'Marie Leroy' }).filter({ hasText: '2025-03-21' });
  await request.getByRole('button', { name: 'Approuver' }).click();
  await expect(managerPage.getByRole('status').filter({ hasText: 'approuvée' })).toBeVisible();
  await employeePage.reload();
  await expect(employeePage.locator('.portal-balance')).toHaveText(/^14\s*jours congés restants$/);
  expect((await employeePage.request.get('/api/employees')).status()).toBe(403);
  await employeePage.setViewportSize({ width: 375, height: 812 });
  expect(await employeePage.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBeTruthy();
  await manager.close();
  await employee.close();
});
