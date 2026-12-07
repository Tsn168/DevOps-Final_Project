import { describe, expect, it } from 'vitest';
import type { Trade } from '@/app/api/portfolio';
import { buildEquitySeries } from './equity';

const trade = (overrides: Partial<Trade> = {}): Trade => ({
  id: 't',
  order_id: 'o',
  symbol: 'BTC/USDT',
  side: 'BUY',
  quantity: '0.01',
  price: '97250.00',
  fee: '0.9725',
  created_at: '2026-12-01T10:00:00Z',
  ...overrides,
});

describe('buildEquitySeries', () => {
  it('returns one point per trade, oldest first', () => {
    const series = buildEquitySeries(
      [
        trade({ id: 'new', created_at: '2026-12-03T00:00:00Z' }),
        trade({ id: 'old', created_at: '2026-12-01T00:00:00Z' }),
      ],
      '1000',
    );
    expect(series).toHaveLength(2);
    expect(series[0].time).toBe('2026-12-01T00:00:00Z');
    expect(series[1].time).toBe('2026-12-03T00:00:00Z');
  });

  it('applies BUY outflows and SELL inflows minus fees', () => {
    const series = buildEquitySeries(
      [
        trade({ side: 'BUY', quantity: '1', price: '100', fee: '1.5' }),
        trade({ side: 'SELL', quantity: '1', price: '120', fee: '1.8' }),
      ],
      '1000',
    );
    // 1000 - (100 + 1.5) = 898.5 ; 898.5 + (120 - 1.8) = 1016.7
    expect(series[0].equity).toBeCloseTo(898.5, 8);
    expect(series[1].equity).toBeCloseTo(1016.7, 8);
  });

  it('falls back to the first trade notional when starting_balance is "0"', () => {
    // Documented behaviour of the `equity === 0` guard: a zero/absent starting
    // balance is treated as "unknown" and replaced by the first notional.
    const series = buildEquitySeries(
      [trade({ side: 'BUY', quantity: '2', price: '50', fee: '0' })],
      '0',
    );
    // fallback equity = 2 * 50 = 100 ; then BUY 2*50 => 100 - 100 = 0
    expect(series[0].equity).toBeCloseTo(0, 8);
  });

  it('falls back to the first trade notional when starting_balance is missing', () => {
    const series = buildEquitySeries(
      [trade({ side: 'SELL', quantity: '1', price: '10', fee: '0' })],
      undefined,
    );
    // fallback = 10 ; then SELL 10 => 10 + 10 = 20
    expect(series[0].equity).toBeCloseTo(20, 8);
  });

  it('is exact for tiny-quantity × large-price notionals', () => {
    // 0.00000001 * 100000000 === 1 exactly in IEEE-754.
    const series = buildEquitySeries(
      [trade({ side: 'BUY', quantity: '0.00000001', price: '100000000', fee: '0' })],
      '5',
    );
    expect(series[0].equity).toBe(4);
  });
});
