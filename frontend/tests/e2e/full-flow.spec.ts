import { expect, test } from '@playwright/test';

// Full flow across services (README B6, owner: Somnang): change a strategy
// setting -> run it now -> an order exists -> the portfolio reflects it ->
// the notification feed answers.
//
// Without E2E_BASE_URL the APIs are mocked so the test runs anywhere. Against a
// real stack (E2E_BASE_URL + a dev:local frontend) it exercises the real
// Strategy/Trading/Portfolio/Notification services.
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
  price: '110.00',
  indicators: { sma_fast: '101.11', sma_slow: '100.47' },
  created_at: '2026-12-01T10:00:00Z',
};

const order = {
  id: 'ord-1',
  symbol: 'BTC/USDT',
  side: 'BUY',
  quantity: '0.00100000',
  status: 'FILLED',
  fill_price: '110.05',
  fee: '0.00011005',
  notional: '0.11005000',
  stop_loss_price: '104.55',
  reject_reason: null,
  reject_detail: null,
  signal_id: 'sig-1',
  created_at: '2026-12-01T10:00:00Z',
};

const performance = {
  equity: '9999.89',
  realized_pnl: '0.00',
  today_realized_pnl: '0.00',
  unrealized_pnl: '-0.11',
  win_rate: 0,
  starting_balance: '10000.00',
  trades_count: 1,
  mark_price_source: 'market_data',
  updated_at: '2026-12-01T10:00:00Z',
};

test.beforeEach(async ({ page }) => {
  if (!useMocks) return;

  await page.route('**/api/strategy/strategies', (route) => route.fulfill({ json: [strategy] }));
  await page.route('**/api/strategy/signals**', (route) => route.fulfill({ json: [signal] }));
  await page.route('**/api/strategy/strategies/sma-btc', async (route) => {
    if (route.request().method() === 'PUT') {
      return route.fulfill({ json: { ...strategy, ...route.request().postDataJSON() } });
    }
    return route.fallback();
  });
  await page.route('**/api/strategy/strategies/sma-btc/run', (route) =>
    route.fulfill({ json: signal }),
  );

  await page.route('**/api/trading/orders**', (route) => {
    if (route.request().method() === 'POST') return route.fulfill({ status: 201, json: order });
    return route.fulfill({ json: [order] });
  });
  await page.route('**/api/trading/risk-rules', (route) =>
    route.fulfill({
      json: { max_position_pct: '10', stop_loss_pct: '5', max_open_orders: 5 },
    }),
  );

  await page.route('**/api/portfolio/balance', (route) =>
    route.fulfill({
      json: { currency: 'USDT', cash: '9999.89', updated_at: '2026-12-01T10:00:00Z' },
    }),
  );
  await page.route('**/api/portfolio/positions', (route) =>
    route.fulfill({
      json: [
        {
          symbol: 'BTC/USDT',
          quantity: '0.00100000',
          avg_entry_price: '110.05',
          mark_price: '110.00',
          unrealized_pnl: '-0.00005',
          realized_pnl: '0.00000000',
          mark_price_source: 'market_data',
        },
      ],
    }),
  );
  await page.route('**/api/portfolio/trades', (route) => route.fulfill({ json: [] }));
  await page.route('**/api/portfolio/performance', (route) => route.fulfill({ json: performance }));

  await page.route('**/api/notification/notifications**', (route) => route.fulfill({ json: [] }));
  await page.route('**/api/notification/settings', (route) =>
    route.fulfill({
      json: { events: ['order.filled'], telegram_chat_id: '', muted: false },
    }),
  );
});

test('strategy -> run -> order -> portfolio -> notification feed', async ({ page, request }) => {
  // 1. Change the strategy settings and save them. Both periods are set so the
  //    test does not depend on whatever a previous run left in strategy-db.
  await page.goto('/strategy');
  const fast = page.getByLabel('SMA fast');
  await expect(fast).toBeVisible();
  await fast.fill('5');
  await page.getByLabel('SMA slow').fill('21');
  await page.getByRole('button', { name: 'Save changes' }).click();
  await expect(page.getByText('Strategy saved.')).toBeVisible();

  // 2. Run the strategy now: a signal is produced.
  await page.getByRole('button', { name: 'Run now' }).click();
  await expect(page.getByText(/Run complete:/)).toBeVisible();

  // 3. Make sure an order exists. On a live market the run above only trades on
  //    a crossover, so place one deterministically and then check the UI.
  if (!useMocks) {
    await request.post('/api/trading/orders', {
      data: { symbol: 'BTC/USDT', side: 'BUY', quantity: '0.001' },
    });
  }
  await page.goto('/orders');
  const orders = page.getByRole('table', { name: 'Order history' });
  await expect(orders).toBeVisible();
  await expect(orders).toContainText('BTC/USDT');

  // 4. The portfolio renders the account (and, on a real stack, the position).
  await page.goto('/portfolio');
  await expect(page.getByText('Cash (USDT)')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Trade ledger' })).toBeVisible();
  if (!useMocks) {
    await expect(page.getByText('BTC/USDT').first()).toBeVisible();
  }

  // 5. The notification feed answers. Telegram itself needs a bot token, so the
  //    test asserts the page, not a delivered message.
  await page.goto('/notifications');
  await expect(page.getByRole('heading', { name: 'Notification history' })).toBeVisible();
});
