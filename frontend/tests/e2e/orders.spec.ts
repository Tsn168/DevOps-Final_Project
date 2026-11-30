import { expect, test } from '@playwright/test';

// Orders & Risk page (owner: Taingchhay). Without E2E_BASE_URL the Trading API
// is mocked, so the test runs before the backend exists. Against a real
// stack it checks the page loads and the risk form round-trips.
const useMocks = !process.env.E2E_BASE_URL;

test.beforeEach(async ({ page }) => {
  if (!useMocks) return;
  let rules = { max_position_pct: '10', stop_loss_pct: '5', max_open_orders: 3 };
  await page.route('**/api/trading/orders**', (route) =>
    route.fulfill({
      json: [
        {
          id: 'o-1',
          symbol: 'BTC/USDT',
          side: 'BUY',
          quantity: '0.01',
          status: 'FILLED',
          fill_price: '97250.00',
          fee: '0.9725',
          notional: '972.50',
          stop_loss_price: '92387.50',
          reject_reason: null,
          reject_detail: null,
          signal_id: 's-1',
          created_at: '2026-12-01T10:00:00Z',
        },
      ],
    }),
  );
  await page.route('**/api/trading/risk-rules', async (route) => {
    if (route.request().method() === 'PUT') rules = route.request().postDataJSON();
    await route.fulfill({ json: rules });
  });
});

test('shows orders and saves risk rules', async ({ page }) => {
  await page.goto('/orders');

  if (useMocks) {
    await expect(page.getByRole('table', { name: 'Order history' })).toContainText('BTC/USDT');
  }

  const maxOpen = page.getByLabel('Max open positions');
  await expect(maxOpen).toBeVisible();
  await maxOpen.fill('4');
  await page.getByRole('button', { name: 'Save rules' }).click();
  await expect(page.getByText('Risk rules saved.')).toBeVisible();
});
