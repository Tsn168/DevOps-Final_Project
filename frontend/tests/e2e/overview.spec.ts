import { expect, test } from '@playwright/test';

// Overview page (owner: Rayu). Without E2E_BASE_URL the Portfolio and Strategy
// APIs are mocked, so the test runs before the backend exists. Against a real
// stack it checks the page loads with live data.
const useMocks = !process.env.E2E_BASE_URL;

const performance = {
  equity: '10012.50',
  realized_pnl: '-12.00',
  today_realized_pnl: '-3.50',
  unrealized_pnl: '24.50',
  win_rate: 62.5,
  starting_balance: '10000.00',
  trades_count: 1,
  updated_at: '2026-12-07T10:00:00Z',
};

const trade = {
  id: 't-1',
  order_id: 'o-1',
  symbol: 'BTC/USDT',
  side: 'BUY',
  quantity: '0.01',
  price: '97250.00',
  fee: '0.9725',
  created_at: '2026-12-01T10:00:00Z',
};

const strategy = {
  id: 'sma-btc',
  name: 'SMA crossover',
  symbol: 'BTC/USDT',
  enabled: true,
  params: { sma_fast: 9, sma_slow: 21 },
};

test.beforeEach(async ({ page }) => {
  if (!useMocks) return;
  await page.route('**/api/portfolio/performance', (route) => route.fulfill({ json: performance }));
  await page.route('**/api/portfolio/trades**', (route) => route.fulfill({ json: [trade] }));
  await page.route('**/api/strategy/strategies', (route) => route.fulfill({ json: [strategy] }));
});

test('shows the account snapshot and recent trades', async ({ page }) => {
  await page.goto('/');

  await expect(page.getByRole('heading', { name: 'Overview' })).toBeVisible();
  await expect(page.getByText('Equity')).toBeVisible();
  await expect(page.getByText("Today's PnL")).toBeVisible();
  await expect(page.getByText('Win rate')).toBeVisible();
  await expect(page.getByText('Bot status')).toBeVisible();

  if (useMocks) {
    await expect(page.getByText('10,012.50')).toBeVisible();
    // The headline is today's realised PnL, not the all-time total (-12.00).
    await expect(page.getByText('-3.50')).toBeVisible();
    await expect(page.getByText('Running')).toBeVisible();
    await expect(page.getByRole('table', { name: 'Last 5 trades' })).toContainText('BTC/USDT');
  }

  await expect(page.getByRole('heading', { name: 'Last 5 trades' })).toBeVisible();
});
