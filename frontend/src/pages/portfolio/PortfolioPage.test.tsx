import { describe, expect, it } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PortfolioPage } from './PortfolioPage';
import { mockApi, renderWithProviders } from '@/test/utils';
import type { Balance, Performance, Position, Trade } from '@/app/api/portfolio';

const balance: Balance = {
  currency: 'USDT',
  cash: '9500.00000000',
  updated_at: '2026-12-07T10:00:00Z',
};

const performance: Performance = {
  equity: '10012.50',
  realized_pnl: '-12.00',
  today_realized_pnl: '-12.00',
  unrealized_pnl: '24.50',
  win_rate: 62.5,
  starting_balance: '10000.00',
  trades_count: 3,
  mark_price_source: 'market_data',
  updated_at: '2026-12-07T10:00:00Z',
};

const positions: Position[] = [
  {
    symbol: 'BTC/USDT',
    quantity: '0.01000000',
    avg_entry_price: '97250.00',
    mark_price: '98000.00',
    unrealized_pnl: '7.50',
    realized_pnl: '0.00',
    mark_price_source: 'market_data',
  },
  {
    symbol: 'ETH/USDT',
    quantity: '0.50000000',
    avg_entry_price: '3500.00',
    mark_price: '3400.00',
    unrealized_pnl: '-50.00',
    realized_pnl: '0.00',
    mark_price_source: 'market_data',
  },
];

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

// Deliberately out of order: the ledger must sort newest first itself.
const trades: Trade[] = [
  trade('t-1', 'BUY', '2026-12-01T10:00:00Z'),
  trade('t-3', 'SELL', '2026-12-03T10:00:00Z'),
  trade('t-2', 'BUY', '2026-12-02T10:00:00Z', 'ETH/USDT'),
];

const routes = {
  'GET /api/portfolio/balance': { body: balance },
  'GET /api/portfolio/performance': { body: performance },
  'GET /api/portfolio/positions': { body: positions },
  'GET /api/portfolio/trades': { body: trades },
};

describe('PortfolioPage', () => {
  it('shows the balance cards and the positions table with unrealised PnL', async () => {
    mockApi(routes);
    renderWithProviders(<PortfolioPage />);

    expect(await screen.findByText('9,500.00')).toBeInTheDocument();
    expect(screen.getByText('10,012.50')).toBeInTheDocument();
    expect(screen.getByText('-12.00')).toBeInTheDocument();
    expect(screen.getByText('24.50')).toBeInTheDocument();

    const table = await screen.findByRole('table', { name: 'Open positions' });
    const rows = within(table).getAllByRole('row');
    expect(rows).toHaveLength(3);
    expect(rows[1]).toHaveTextContent('BTC/USDT');
    expect(rows[1]).toHaveTextContent('7.50');
    expect(rows[2]).toHaveTextContent('ETH/USDT');
    expect(rows[2]).toHaveTextContent('-50.00');
    expect(within(table).getByText('7.50')).toHaveClass('text-emerald-600');
    expect(within(table).getByText('-50.00')).toHaveClass('text-red-600');
  });

  it('renders the trade ledger newest first', async () => {
    mockApi(routes);
    renderWithProviders(<PortfolioPage />);

    const table = await screen.findByRole('table', { name: 'Trade ledger' });
    const rows = within(table).getAllByRole('row');
    expect(rows).toHaveLength(4);
    // Sorting puts 3 Dec first even though the payload listed 1 Dec first.
    expect(rows[1]).toHaveTextContent('SELL');
    expect(rows[2]).toHaveTextContent('ETH/USDT');
    expect(rows[3]).toHaveTextContent('BUY');
    expect(within(table).getAllByText('BUY')).toHaveLength(2);
  });

  it('plots the estimated equity curve from the recorded trades', async () => {
    mockApi(routes);
    renderWithProviders(<PortfolioPage />);

    expect(
      await screen.findByRole('img', { name: 'Estimated equity curve across recorded trades' }),
    ).toBeInTheDocument();
    expect(screen.getByText(/Estimated equity from/)).toBeInTheDocument();
  });

  it('resets the portfolio once and then refetches', async () => {
    const fetchMock = mockApi({
      ...routes,
      'POST /api/portfolio/reset': { body: { status: 'reset' } },
    });
    renderWithProviders(<PortfolioPage />);

    await screen.findByRole('table', { name: 'Open positions' });
    await userEvent.click(screen.getByRole('button', { name: 'Reset portfolio' }));

    // Nothing is sent until the inline confirmation is accepted.
    expect(fetchMock).not.toHaveBeenCalledWith(
      '/api/portfolio/reset',
      expect.objectContaining({ method: 'POST' }),
    );

    await userEvent.click(screen.getByRole('button', { name: 'Confirm reset' }));

    expect(await screen.findByText('Portfolio reset.')).toBeInTheDocument();
    const posts = fetchMock.mock.calls.filter(
      ([url, init]) => url === '/api/portfolio/reset' && init?.method === 'POST',
    );
    expect(posts).toHaveLength(1);

    await waitFor(() => {
      const gets = fetchMock.mock.calls.filter(([url]) => url === '/api/portfolio/positions');
      expect(gets.length).toBeGreaterThanOrEqual(2);
    });
  });

  it('can cancel the reset confirmation', async () => {
    const fetchMock = mockApi(routes);
    renderWithProviders(<PortfolioPage />);

    await userEvent.click(await screen.findByRole('button', { name: 'Reset portfolio' }));
    await userEvent.click(screen.getByRole('button', { name: 'Cancel' }));

    expect(screen.getByRole('button', { name: 'Reset portfolio' })).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalledWith(
      '/api/portfolio/reset',
      expect.objectContaining({ method: 'POST' }),
    );
  });

  it('shows the server error when the reset fails', async () => {
    mockApi({
      ...routes,
      'POST /api/portfolio/reset': { status: 503, body: { detail: 'Portfolio unavailable' } },
    });
    renderWithProviders(<PortfolioPage />);

    await userEvent.click(await screen.findByRole('button', { name: 'Reset portfolio' }));
    await userEvent.click(screen.getByRole('button', { name: 'Confirm reset' }));

    expect(await screen.findByText('Could not reset: Portfolio unavailable')).toBeInTheDocument();
  });

  it('shows the empty state when there are no positions', async () => {
    mockApi({ ...routes, 'GET /api/portfolio/positions': { body: [] } });
    renderWithProviders(<PortfolioPage />);

    expect(await screen.findByText('No open positions.')).toBeInTheDocument();
  });

  it('shows the error state when a region fails', async () => {
    mockApi({
      ...routes,
      'GET /api/portfolio/positions': { status: 503, body: { detail: 'Positions unavailable' } },
    });
    renderWithProviders(<PortfolioPage />);

    expect(await screen.findByRole('alert')).toHaveTextContent('Positions unavailable');
  });

  it('refetches every portfolio region after a reset (prefix key match)', async () => {
    const fetchMock = mockApi({
      ...routes,
      'POST /api/portfolio/reset': { body: { status: 'reset' } },
    });
    const { queryClient } = renderWithProviders(<PortfolioPage />);

    // Wait until every region has loaded once.
    await screen.findByRole('table', { name: 'Open positions' });
    await screen.findByRole('table', { name: 'Trade ledger' });
    await waitFor(() => {
      expect(queryClient.getQueryData(['portfolio', 'performance'])).toBeDefined();
      expect(queryClient.getQueryData(['portfolio', 'balance'])).toBeDefined();
      expect(queryClient.getQueryData(['portfolio', 'trades', 200])).toBeDefined();
    });

    const callCount = (path: string) =>
      fetchMock.mock.calls.filter(([url]) => url === `/api${path}`).length;
    const before = {
      performance: callCount('/portfolio/performance'),
      balance: callCount('/portfolio/balance'),
      trades: callCount('/portfolio/trades?limit=200'),
      positions: callCount('/portfolio/positions'),
    };

    await userEvent.click(screen.getByRole('button', { name: 'Reset portfolio' }));
    await userEvent.click(screen.getByRole('button', { name: 'Confirm reset' }));
    expect(await screen.findByText('Portfolio reset.')).toBeInTheDocument();

    // invalidateQueries({queryKey:['portfolio']}) must refetch every prefix match.
    await waitFor(() => {
      expect(callCount('/portfolio/performance')).toBeGreaterThan(before.performance);
      expect(callCount('/portfolio/balance')).toBeGreaterThan(before.balance);
      expect(callCount('/portfolio/trades?limit=200')).toBeGreaterThan(before.trades);
      expect(callCount('/portfolio/positions')).toBeGreaterThan(before.positions);
    });
  });

  it('renders zero PnL as neutral, not red or green', async () => {
    mockApi({
      ...routes,
      'GET /api/portfolio/positions': {
        body: [
          {
            symbol: 'BTC/USDT',
            quantity: '0.01000000',
            avg_entry_price: '97250.00',
            mark_price: '97250.00',
            unrealized_pnl: '0.00000000',
            realized_pnl: '0.00000000',
            mark_price_source: 'market_data',
          },
        ],
      },
    });
    renderWithProviders(<PortfolioPage />);

    const table = await screen.findByRole('table', { name: 'Open positions' });
    const zero = within(table).getByText('0.00');
    expect(zero).toHaveClass('text-slate-900');
    expect(zero).not.toHaveClass('text-emerald-600');
    expect(zero).not.toHaveClass('text-red-600');
  });

  it('does not badge a mark price that came from Market Data', async () => {
    mockApi(routes);
    renderWithProviders(<PortfolioPage />);

    const table = await screen.findByRole('table', { name: 'Open positions' });
    expect(within(table).queryByText('stale')).not.toBeInTheDocument();
  });

  it('badges a fallback mark price and still shows the mark price', async () => {
    mockApi({
      ...routes,
      'GET /api/portfolio/positions': {
        body: [
          {
            symbol: 'BTC/USDT',
            quantity: '0.01000000',
            avg_entry_price: '97250.00',
            mark_price: '97250.00',
            unrealized_pnl: '0.00000000',
            realized_pnl: '0.00000000',
            mark_price_source: 'fallback',
          },
        ],
      },
    });
    renderWithProviders(<PortfolioPage />);

    const table = await screen.findByRole('table', { name: 'Open positions' });
    const row = within(table).getAllByRole('row')[1];
    expect(within(row).getByText('stale')).toBeInTheDocument();
    expect(row).toHaveTextContent('97,250.00');
  });

  it('explains a stale mark price in the badge title', async () => {
    mockApi({
      ...routes,
      'GET /api/portfolio/positions': {
        body: [
          {
            symbol: 'ETH/USDT',
            quantity: '0.50000000',
            avg_entry_price: '3500.00',
            mark_price: '3500.00',
            unrealized_pnl: '0.00000000',
            realized_pnl: '0.00000000',
            mark_price_source: 'fallback',
          },
        ],
      },
    });
    renderWithProviders(<PortfolioPage />);

    const badge = await screen.findByTitle(/Market Data unavailable/);
    expect(badge).toHaveTextContent('stale');
  });

  it('gives the equity svg an accessible name and a title per point', async () => {
    mockApi(routes);
    renderWithProviders(<PortfolioPage />);

    const svg = await screen.findByRole('img', {
      name: 'Estimated equity curve across recorded trades',
    });
    expect(svg).toHaveAttribute('role', 'img');
    expect(svg).toHaveAttribute('aria-label', 'Estimated equity curve across recorded trades');
    expect(svg.querySelectorAll('circle')).toHaveLength(trades.length);
    expect(svg.querySelectorAll('title').length).toBeGreaterThanOrEqual(trades.length);
  });

  it('shows the empty chart state with a single trade (never evaluates Math.min([]))', async () => {
    mockApi({ ...routes, 'GET /api/portfolio/trades': { body: [trades[0]] } });
    renderWithProviders(<PortfolioPage />);

    expect(
      await screen.findByText('At least two trades are needed to plot a curve.'),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole('img', { name: 'Estimated equity curve across recorded trades' }),
    ).not.toBeInTheDocument();
  });

  it('draws a non-degenerate line when every equity value is identical', async () => {
    // BUY then SELL at the same price with zero fee returns to the same equity,
    // so spread === 0 and the `|| 1` guard must keep the polyline finite.
    const flat = [
      { ...trades[0], id: 'f1', side: 'BUY' as const, created_at: '2026-12-01T00:00:00Z' },
      { ...trades[0], id: 'f2', side: 'SELL' as const, created_at: '2026-12-02T00:00:00Z', fee: '0' },
    ];
    mockApi({ ...routes, 'GET /api/portfolio/trades': { body: flat } });
    renderWithProviders(<PortfolioPage />);

    const svg = await screen.findByRole('img', {
      name: 'Estimated equity curve across recorded trades',
    });
    const polyline = svg.querySelector('polyline');
    const points = polyline?.getAttribute('points') ?? '';
    expect(points).not.toMatch(/NaN|Infinity/);
    const xs = points.split(' ').map((p) => Number(p.split(',')[0]));
    expect(xs).toHaveLength(2);
    expect(xs[0]).not.toBe(xs[1]); // distinct x => not collapsed to one point
  });
});
