import { expect, test } from '@playwright/test';

// Strategy page (owner: Somnang). Without E2E_BASE_URL the Strategy API is
// mocked, so the test runs before the backend exists. Against a real stack it
// checks the page loads and the settings form round-trips.
const useMocks = !process.env.E2E_BASE_URL;

const strategy = {
  id: 'sma-btc',
  name: 'SMA crossover',
  symbol: 'BTC/USDT',
  enabled: true,
  params: { sma_fast: 9, sma_slow: 21 },
};

const signal = {
  id: 'sig-1',
  strategy_id: 'sma-btc',
  symbol: 'BTC/USDT',
  signal: 'BUY',
  price: '97250.00',
  created_at: '2026-12-01T10:00:00Z',
};

test.beforeEach(async ({ page }) => {
  if (!useMocks) return;
  await page.route('**/api/strategy/strategies', (route) => route.fulfill({ json: [strategy] }));
  await page.route('**/api/strategy/signals', (route) => route.fulfill({ json: [signal] }));
  await page.route('**/api/strategy/strategies/sma-btc', async (route) => {
    if (route.request().method() !== 'PUT') return route.fallback();
    await route.fulfill({ json: { ...strategy, ...route.request().postDataJSON() } });
  });
  await page.route('**/api/strategy/strategies/sma-btc/run', (route) =>
    route.fulfill({ json: signal }),
  );
});

test('shows signals, saves settings and runs the strategy', async ({ page }) => {
  await page.goto('/strategy');

  if (useMocks) {
    await expect(page.getByRole('table', { name: 'Signal history' })).toContainText('BTC/USDT');
  }

  const slow = page.getByLabel('SMA slow');
  await expect(slow).toBeVisible();
  await page.getByLabel('SMA fast').fill('5');
  await slow.fill('21');
  await page.getByRole('button', { name: 'Save changes' }).click();
  await expect(page.getByText('Strategy saved.')).toBeVisible();

  // Against a real stack a run can legitimately fail (not enough candles, or
  // Market Data down), so accept a clearly reported error as well.
  await page.getByRole('button', { name: 'Run now' }).click();
  await expect(page.getByText(/Run complete:|Could not run:/)).toBeVisible();
});
