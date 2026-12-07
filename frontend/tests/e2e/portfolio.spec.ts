import { expect, test } from '@playwright/test';

// Portfolio page (owner: Rayu). Without E2E_BASE_URL the Portfolio API is
// mocked, so the test runs before the backend exists. Against a real stack it
// checks the page loads with live data and the reset control is present.
const useMocks = !process.env.E2E_BASE_URL;

const balance = { currency: 'USDT', cash: '9500.00000000', updated_at: '2026-12-07T10:00:00Z' };

const performance = {
  equity: '10012.50',
  realized_pnl: '-12.00',
  unrealized_pnl: '24.50',
  win_rate: 62.5,
  starting_balance: '10000.00',
  trades_count: 2,
  updated_at: '2026-12-07T10:00:00Z',
};

const position = {
  symbol: 'BTC/USDT',
  quantity: '0.01000000',
  avg_entry_price: '97250.00',
  mark_price: '98000.00',
  unrealized_pnl: '7.50',
  realized_pnl: '0.00',
};

const trades = [
  {
    id: 't-2',
    order_id: 'o-2',
    symbol: 'BTC/USDT',
    side: 'SELL',
    quantity: '0.01',
    price: '98000.00',
    fee: '0.98',
    created_at: '2026-12-02T10:00:00Z',
  },
  {
    id: 't-1',
    order_id: 'o-1',
    symbol: 'BTC/USDT',
    side: 'BUY',
    quantity: '0.01',
    price: '97250.00',
    fee: '0.9725',
    created_at: '2026-12-01T10:00:00Z',
  },
];

test.beforeEach(async ({ page }) => {
  if (!useMocks) return;
  await page.route('**/api/portfolio/balance', (route) => route.fulfill({ json: balance }));
  await page.route('**/api/portfolio/performance', (route) => route.fulfill({ json: performance }));
  await page.route('**/api/portfolio/positions', (route) => route.fulfill({ json: [position] }));
  await page.route('**/api/portfolio/trades**', (route) => route.fulfill({ json: trades }));
  await page.route('**/api/portfolio/reset', (route) =>
    route.fulfill({ json: { status: 'reset' } }),
  );
});

test('shows balances, positions, the equity curve and the trade ledger', async ({ page }) => {
  await page.goto('/portfolio');

  await expect(page.getByRole('heading', { name: 'Portfolio' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Reset portfolio' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Open positions' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Trade ledger' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Est. equity' })).toBeVisible();

  if (useMocks) {
    await expect(page.getByText('9,500.00')).toBeVisible();
    await expect(page.getByRole('table', { name: 'Open positions' })).toContainText('BTC/USDT');
    await expect(page.getByRole('table', { name: 'Trade ledger' })).toContainText('SELL');
  }
});
