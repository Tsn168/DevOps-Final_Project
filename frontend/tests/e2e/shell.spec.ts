import { expect, test } from '@playwright/test';

// Example E2E test for the app shell (owner: Taingchhay). Works with or
// without the backend running: it only checks the shell itself.
test('dashboard loads and navigation works', async ({ page }) => {
  await page.goto('/');

  await expect(page).toHaveTitle('Autonomous Trading Bot');
  await expect(page.getByLabel('System status')).toBeVisible();

  const nav = page.getByRole('navigation', { name: 'Main' });
  await nav.getByRole('link', { name: 'Orders & Risk' }).click();
  await expect(page).toHaveURL(/\/orders$/);
  await expect(page.getByRole('heading', { name: 'Orders & Risk' })).toBeVisible();
});

test('deep links work (SPA fallback)', async ({ page }) => {
  await page.goto('/portfolio');
  await expect(page.getByRole('heading', { name: 'Portfolio' })).toBeVisible();
});
