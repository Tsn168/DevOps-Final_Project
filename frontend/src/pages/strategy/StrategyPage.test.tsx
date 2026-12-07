import { describe, expect, it } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { StrategyPage } from './StrategyPage';
import { mockApi, renderWithProviders } from '@/test/utils';
import type { Signal, Strategy } from '@/app/api/strategy';

const strategy: Strategy = {
  id: 'sma-btc',
  name: 'SMA crossover',
  symbol: 'BTC/USDT',
  enabled: true,
  params: { sma_fast: 9, sma_slow: 21 },
};

const buy: Signal = {
  id: 'sig-1',
  strategy_id: 'sma-btc',
  symbol: 'BTC/USDT',
  signal: 'BUY',
  price: '97250.00',
  created_at: '2026-12-01T10:00:00Z',
};

const hold: Signal = {
  ...buy,
  id: 'sig-2',
  signal: 'HOLD',
  price: '98000.00',
  created_at: '2026-12-02T10:00:00Z',
};

const routes = {
  'GET /api/strategy/strategies': { body: [strategy] },
  'GET /api/strategy/signals': { body: [buy, hold] },
};

describe('StrategyPage', () => {
  it('shows the strategy settings and newest signals first', async () => {
    mockApi(routes);
    renderWithProviders(<StrategyPage />);

    expect(await screen.findByRole('heading', { name: 'SMA crossover' })).toBeInTheDocument();

    const table = await screen.findByRole('table', { name: 'Signal history' });
    const rows = within(table).getAllByRole('row');
    expect(rows).toHaveLength(3);
    expect(rows[1]).toHaveTextContent('HOLD');
    expect(rows[1]).toHaveTextContent('98,000.00');
    expect(rows[2]).toHaveTextContent('BUY');
    expect(rows[2]).toHaveTextContent('97,250.00');
  });

  it('validates SMA periods before saving', async () => {
    const fetchMock = mockApi(routes);
    renderWithProviders(<StrategyPage />);

    const fast = await screen.findByLabelText('SMA fast');
    await userEvent.clear(fast);
    await userEvent.type(fast, '30');
    await userEvent.click(screen.getByRole('button', { name: 'Save changes' }));

    expect(await screen.findByText('SMA slow must be greater than SMA fast.')).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalledWith(
      '/api/strategy/strategies/sma-btc',
      expect.objectContaining({ method: 'PUT' }),
    );
  });

  it('saves the symbol, periods and enabled flag with PUT', async () => {
    const fetchMock = mockApi({
      ...routes,
      'PUT /api/strategy/strategies/sma-btc': (init) => ({
        body: { ...strategy, ...JSON.parse(String(init?.body)) },
      }),
    });
    renderWithProviders(<StrategyPage />);

    const symbol = await screen.findByLabelText('Symbol');
    await userEvent.clear(symbol);
    await userEvent.type(symbol, 'eth/usdt');
    const slow = screen.getByLabelText('SMA slow');
    await userEvent.clear(slow);
    await userEvent.type(slow, '30');
    await userEvent.click(screen.getByLabelText('Enabled'));
    await userEvent.click(screen.getByRole('button', { name: 'Save changes' }));

    expect(await screen.findByText('Strategy saved.')).toBeInTheDocument();
    const put = fetchMock.mock.calls.find(([, init]) => init?.method === 'PUT');
    expect(put?.[0]).toBe('/api/strategy/strategies/sma-btc');
    expect(JSON.parse(String(put?.[1]?.body))).toEqual({
      symbol: 'ETH/USDT',
      enabled: false,
      params: { sma_fast: 9, sma_slow: 30 },
    });
  });

  it('runs the strategy and refreshes the signal history', async () => {
    const fetchMock = mockApi({
      ...routes,
      'POST /api/strategy/strategies/sma-btc/run': { body: buy },
    });
    renderWithProviders(<StrategyPage />);

    await userEvent.click(await screen.findByRole('button', { name: 'Run now' }));

    const result = await screen.findByText(/Run complete:/);
    expect(within(result).getByText('BUY')).toBeInTheDocument();
    const posts = fetchMock.mock.calls.filter(
      ([url, init]) => url === '/api/strategy/strategies/sma-btc/run' && init?.method === 'POST',
    );
    expect(posts).toHaveLength(1);
    await waitFor(() => {
      const gets = fetchMock.mock.calls.filter(([url]) => url === '/api/strategy/signals');
      expect(gets.length).toBeGreaterThanOrEqual(2);
    });
  });

  it('shows server errors from save and run', async () => {
    mockApi({
      ...routes,
      'PUT /api/strategy/strategies/sma-btc': { status: 422, body: { detail: 'bad symbol' } },
      'POST /api/strategy/strategies/sma-btc/run': {
        status: 503,
        body: { detail: 'Market Data down' },
      },
    });
    renderWithProviders(<StrategyPage />);

    await userEvent.click(await screen.findByRole('button', { name: 'Save changes' }));
    expect(await screen.findByText('Could not save: bad symbol')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Run now' }));
    expect(await screen.findByText('Could not run: Market Data down')).toBeInTheDocument();
  });

  it('shows empty and error states', async () => {
    mockApi({
      'GET /api/strategy/strategies': { body: [] },
      'GET /api/strategy/signals': { status: 503, body: { detail: 'Strategy unavailable' } },
    });
    renderWithProviders(<StrategyPage />);

    expect(await screen.findByText('No strategies configured.')).toBeInTheDocument();
    expect(await screen.findByRole('alert')).toHaveTextContent('Strategy unavailable');
  });
});
