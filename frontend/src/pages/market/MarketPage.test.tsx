import { describe, expect, it } from 'vitest';
import { screen } from '@testing-library/react';
import { MarketPage } from './MarketPage';
import { mockApi, renderWithProviders } from '@/test/utils';

describe('MarketPage', () => {
  it('shows tracked pairs, latest price and candle chart', async () => {
    const candles = Array.from({ length: 25 }, (_, index) => {
      const close = 100 + index;
      return {
        timestamp: new Date(Date.UTC(2026, 11, 1, 10, index)).toISOString(),
        open: String(close - 1),
        high: String(close + 2),
        low: String(close - 2),
        close: String(close),
        volume: '12',
      };
    });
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
        body: candles,
      },
    });

    renderWithProviders(<MarketPage />);
    expect(await screen.findByText('67,234.12')).toBeInTheDocument();
    expect(screen.getByText('Cached')).toBeInTheDocument();
    expect(
      await screen.findByRole('img', {
        name: 'BTC/USDT candlestick chart with SMA 9 and SMA 21',
      }),
    ).toBeInTheDocument();
    expect(screen.getByText('SMA 9')).toBeInTheDocument();
    expect(screen.getByTestId('sma-fast-line').getAttribute('points')?.split(' ')).toHaveLength(17);
    expect(screen.getByTestId('sma-slow-line').getAttribute('points')?.split(' ')).toHaveLength(5);
  });

  it('shows API failures instead of substituting sample market data', async () => {
    mockApi({
      'GET /api/market/symbols': { status: 503, body: { detail: 'Market data unavailable' } },
    });
    renderWithProviders(<MarketPage />);
    expect(await screen.findByRole('alert')).toHaveTextContent('Market data unavailable');
  });
});
