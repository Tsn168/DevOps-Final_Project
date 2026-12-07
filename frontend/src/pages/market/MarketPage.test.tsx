import { describe, expect, it } from 'vitest';
import { screen } from '@testing-library/react';
import { MarketPage } from './MarketPage';
import { mockApi, renderWithProviders } from '@/test/utils';

describe('MarketPage', () => {
  it('shows tracked pairs, latest price and candle chart', async () => {
    mockApi({
      'GET /api/market/symbols': { body: ['BTC/USDT'] },
      'GET /api/market/prices/BTC%2FUSDT': {
        body: {
          symbol: 'BTC/USDT',
          price: '67234.12',
          timestamp: '2026-12-01T10:00:00Z',
          cached: true,
        },
      },
      'GET /api/market/candles/BTC%2FUSDT?interval=1m&limit=100': {
        body: [
          {
            timestamp: '2026-12-01T10:00:00Z',
            open: '67000',
            high: '67500',
            low: '66900',
            close: '67234',
            volume: '12',
          },
        ],
      },
    });

    renderWithProviders(<MarketPage />);
    expect(await screen.findByText('67,234.12')).toBeInTheDocument();
    expect(screen.getByText('Cached')).toBeInTheDocument();
    expect(
      await screen.findByRole('img', { name: 'BTC/USDT candlestick chart' }),
    ).toBeInTheDocument();
  });

  it('shows API failures instead of substituting sample market data', async () => {
    mockApi({
      'GET /api/market/symbols': { status: 503, body: { detail: 'Market data unavailable' } },
    });
    renderWithProviders(<MarketPage />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Market data unavailable');
  });
});
