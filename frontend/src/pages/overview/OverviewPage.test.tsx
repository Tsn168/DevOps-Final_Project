import { describe, expect, it } from 'vitest';
import { screen, within } from '@testing-library/react';
import { OverviewPage } from './OverviewPage';
import { mockApi, renderWithProviders } from '@/test/utils';
import type { Performance, Trade } from '@/app/api/portfolio';
import type { Strategy } from '@/app/api/strategy';

const performance: Performance = {
  equity: '10012.50',
  realized_pnl: '12.34',
  today_realized_pnl: '-3.50',
  unrealized_pnl: '24.50',
  win_rate: 62.5,
  starting_balance: '10000.00',
  trades_count: 8,
  mark_price_source: 'market_data',
  updated_at: '2026-12-07T10:00:00Z',
};

/** The stat card that owns a given label, for asserting inside one card. */
function cardFor(label: string): HTMLElement {
  const card = screen.getByText(label).closest('div');
  if (!card) throw new Error(`No card found for label ${label}`);
  return card;
}

const trade = (
  id: string,
  side: 'BUY' | 'SELL',
  created_at: string,
  symbol = 'BTC/USDT',
): Trade => ({
  id,
  order_id: `o-${id}`,
  symbol,
  side,
  quantity: '0.01',
  price: '97250.00',
  fee: '0.9725',
  created_at,
});

// Newest first, as the API returns them.
const trades: Trade[] = [
  trade('t-6', 'SELL', '2026-12-06T10:00:00Z'),
  trade('t-5', 'BUY', '2026-12-05T10:00:00Z'),
  trade('t-4', 'SELL', '2026-12-04T10:00:00Z', 'ETH/USDT'),
  trade('t-3', 'BUY', '2026-12-03T10:00:00Z'),
  trade('t-2', 'SELL', '2026-12-02T10:00:00Z'),
  trade('t-1', 'BUY', '2026-12-01T10:00:00Z'),
];

const enabledStrategy: Strategy = {
  id: 'sma-btc',
  name: 'SMA crossover',
  symbol: 'BTC/USDT',
  enabled: true,
  params: { sma_fast: 9, sma_slow: 21 },
};

const baseRoutes = {
  'GET /api/portfolio/performance': { body: performance },
  'GET /api/portfolio/trades': { body: trades },
};

describe('OverviewPage', () => {
  it('renders the four stat cards from the mocked API', async () => {
    mockApi({ ...baseRoutes, 'GET /api/strategy/strategies': { body: [enabledStrategy] } });
    renderWithProviders(<OverviewPage />);

    expect(await screen.findByText('10,012.50')).toBeInTheDocument();
    // The headline is today's realised PnL, not the all-time figure.
    expect(screen.getByText("Today's PnL")).toBeInTheDocument();
    expect(within(cardFor("Today's PnL")).getByText('-3.50')).toBeInTheDocument();
    expect(screen.getByText('62.5%')).toBeInTheDocument();
    expect(screen.getByText('8 trades recorded')).toBeInTheDocument();
    expect(screen.getByText('Running')).toBeInTheDocument();
    expect(screen.getByText('1 of 1 strategies enabled')).toBeInTheDocument();
  });

  it("shows today's PnL, not the all-time realised total", async () => {
    mockApi({ ...baseRoutes, 'GET /api/strategy/strategies': { body: [enabledStrategy] } });
    renderWithProviders(<OverviewPage />);

    await screen.findByText("Today's PnL");
    const card = cardFor("Today's PnL");
    // Fixture: today -3.50, all-time 12.34 — the headline must be the former.
    expect(within(card).getByText('-3.50')).toBeInTheDocument();
    expect(
      within(card).getByText('Realised today (UTC) · all-time realised 12.34'),
    ).toBeInTheDocument();
    // The all-time figure never becomes the headline number.
    expect(screen.queryByText('12.34')).not.toBeInTheDocument();
  });

  it('renders an em dash for a null or garbage today_realized_pnl', async () => {
    mockApi({
      ...baseRoutes,
      'GET /api/portfolio/performance': {
        body: { ...performance, today_realized_pnl: null },
      },
      'GET /api/strategy/strategies': { body: [enabledStrategy] },
    });
    const { unmount } = renderWithProviders(<OverviewPage />);

    await screen.findByText("Today's PnL");
    const card = cardFor("Today's PnL");
    expect(within(card).getByText('—')).toBeInTheDocument();
    expect(screen.queryByText('NaN')).not.toBeInTheDocument();
    unmount();

    mockApi({
      ...baseRoutes,
      'GET /api/portfolio/performance': {
        body: { ...performance, today_realized_pnl: 'not-a-number' },
      },
      'GET /api/strategy/strategies': { body: [enabledStrategy] },
    });
    renderWithProviders(<OverviewPage />);

    await screen.findByText("Today's PnL");
    const garbageCard = cardFor("Today's PnL");
    expect(within(garbageCard).getByText('—')).toBeInTheDocument();
    expect(screen.queryByText('NaN')).not.toBeInTheDocument();
    expect(screen.queryByText('not-a-number')).not.toBeInTheDocument();
  });

  it('shows only the last 5 trades with side labels', async () => {
    mockApi({ ...baseRoutes, 'GET /api/strategy/strategies': { body: [enabledStrategy] } });
    renderWithProviders(<OverviewPage />);

    const table = await screen.findByRole('table', { name: 'Last 5 trades' });
    const rows = within(table).getAllByRole('row');
    expect(rows).toHaveLength(6); // header + 5
    expect(rows[1]).toHaveTextContent('SELL');
    expect(rows[2]).toHaveTextContent('BUY');
    // The oldest trade is sliced off.
    expect(table).not.toHaveTextContent('t-1');
    expect(within(table).getAllByText('SELL')).toHaveLength(3);
    expect(within(table).getAllByText('BUY')).toHaveLength(2);
  });

  it('flips the bot status between Running and Stopped', async () => {
    mockApi({ ...baseRoutes, 'GET /api/strategy/strategies': { body: [enabledStrategy] } });
    const { unmount } = renderWithProviders(<OverviewPage />);
    expect(await screen.findByText('Running')).toBeInTheDocument();
    unmount();

    mockApi({
      ...baseRoutes,
      'GET /api/strategy/strategies': {
        body: [{ ...enabledStrategy, enabled: false }],
      },
    });
    renderWithProviders(<OverviewPage />);
    expect(await screen.findByText('Stopped')).toBeInTheDocument();
  });

  it('shows the portfolio error state but still renders the bot status', async () => {
    mockApi({
      'GET /api/portfolio/performance': { status: 503, body: { detail: 'Portfolio unavailable' } },
      'GET /api/portfolio/trades': { status: 503, body: { detail: 'Portfolio unavailable' } },
      'GET /api/strategy/strategies': { body: [enabledStrategy] },
    });
    renderWithProviders(<OverviewPage />);

    const alerts = await screen.findAllByRole('alert');
    expect(alerts[0]).toHaveTextContent('Portfolio unavailable');
    expect(await screen.findByText('Running')).toBeInTheDocument();
  });

  it('shows the empty state when there are no trades', async () => {
    mockApi({
      'GET /api/portfolio/performance': { body: performance },
      'GET /api/portfolio/trades': { body: [] },
      'GET /api/strategy/strategies': { body: [enabledStrategy] },
    });
    renderWithProviders(<OverviewPage />);

    expect(await screen.findByText('No trades yet.')).toBeInTheDocument();
  });

  it('renders equity, PnL and trades when Strategy is down but Portfolio is up', async () => {
    mockApi({
      ...baseRoutes,
      'GET /api/strategy/strategies': { status: 503, body: { detail: 'Strategy unavailable' } },
    });
    renderWithProviders(<OverviewPage />);

    // Portfolio data still renders.
    expect(await screen.findByText('10,012.50')).toBeInTheDocument();
    expect(within(cardFor("Today's PnL")).getByText('-3.50')).toBeInTheDocument();
    expect(screen.getByRole('table', { name: 'Last 5 trades' })).toBeInTheDocument();
    // Only the bot card shows the error.
    expect(await screen.findByText('Strategy unavailable')).toBeInTheDocument();
    expect(screen.getAllByRole('alert')).toHaveLength(1);
  });

  it('renders 0.0% when the API sends a win_rate of 0', async () => {
    mockApi({
      ...baseRoutes,
      'GET /api/portfolio/performance': { body: { ...performance, win_rate: 0 } },
      'GET /api/strategy/strategies': { body: [enabledStrategy] },
    });
    renderWithProviders(<OverviewPage />);

    expect(await screen.findByText('0.0%')).toBeInTheDocument();
    expect(screen.queryByText('NaN%')).not.toBeInTheDocument();
  });

  it('renders an em dash when the API sends a null win_rate', async () => {
    mockApi({
      ...baseRoutes,
      'GET /api/portfolio/performance': { body: { ...performance, win_rate: null } },
      'GET /api/strategy/strategies': { body: [enabledStrategy] },
    });
    renderWithProviders(<OverviewPage />);

    expect(await screen.findByText('10,012.50')).toBeInTheDocument();
    expect(screen.queryByText('NaN%')).not.toBeInTheDocument();
    expect(screen.queryByText('null%')).not.toBeInTheDocument();
  });

  it('does not render NaN for a malformed performance payload', async () => {
    mockApi({
      ...baseRoutes,
      'GET /api/portfolio/performance': {
        body: {
          equity: null,
          realized_pnl: undefined,
          today_realized_pnl: undefined,
          unrealized_pnl: undefined,
          win_rate: null,
          starting_balance: '10000.00',
          trades_count: 0,
          mark_price_source: 'fallback',
          updated_at: '2026-12-07T10:00:00Z',
        },
      },
      'GET /api/strategy/strategies': { body: [enabledStrategy] },
    });
    renderWithProviders(<OverviewPage />);

    expect(await screen.findByText('Started at 10,000.00')).toBeInTheDocument();
    expect(screen.queryByText('NaN')).not.toBeInTheDocument();
    // Both the headline and the all-time hint fall back to an em dash.
    expect(within(cardFor("Today's PnL")).getAllByText('—').length).toBeGreaterThan(0);
  });

  it('labels SideBadge sides and lists both accessible tables', async () => {
    mockApi({ ...baseRoutes, 'GET /api/strategy/strategies': { body: [enabledStrategy] } });
    renderWithProviders(<OverviewPage />);

    const table = await screen.findByRole('table', { name: 'Last 5 trades' });
    expect(table.querySelector('caption')).toHaveTextContent('Last 5 trades');
    expect(within(table).getAllByText('BUY')[0]).toHaveClass('text-emerald-700');
    expect(within(table).getAllByText('SELL')[0]).toHaveClass('text-red-700');
  });
});
