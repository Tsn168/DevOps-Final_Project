import { describe, expect, it } from 'vitest';
import type { Strategy } from '@/app/api/strategy';
import { toInput, toUpdate, validateStrategy } from './strategyParams';

const valid = { symbol: 'BTC/USDT', sma_fast: '9', sma_slow: '21', enabled: true };

describe('validateStrategy', () => {
  it('accepts valid values', () => {
    expect(validateStrategy(valid)).toEqual({});
  });

  it.each([
    ['symbol', 'BTCUSDT'],
    ['symbol', ''],
    ['sma_fast', '1'],
    ['sma_fast', '201'],
    ['sma_fast', '9.5'],
    ['sma_slow', '2'],
    ['sma_slow', '501'],
    ['sma_slow', ''],
  ])('rejects %s = %s', (field, value) => {
    expect(validateStrategy({ ...valid, [field]: value })).toHaveProperty(field);
  });

  it('requires SMA slow to be greater than SMA fast', () => {
    expect(validateStrategy({ ...valid, sma_fast: '21', sma_slow: '21' })).toHaveProperty(
      'sma_slow',
    );
    expect(validateStrategy({ ...valid, sma_fast: '30', sma_slow: '21' })).toHaveProperty(
      'sma_slow',
    );
  });

  it('does not compare periods when one is already invalid', () => {
    const errors = validateStrategy({ ...valid, sma_fast: 'abc', sma_slow: '5' });
    expect(errors.sma_fast).toBeDefined();
    expect(errors.sma_slow).toBeUndefined();
  });
});

describe('toInput / toUpdate', () => {
  const strategy: Strategy = {
    id: 'sma-btc',
    name: 'SMA crossover',
    symbol: 'BTC/USDT',
    enabled: false,
    params: { sma_fast: 12, sma_slow: 26 },
  };

  it('reads SMA periods from the strategy params', () => {
    expect(toInput(strategy)).toEqual({
      symbol: 'BTC/USDT',
      sma_fast: '12',
      sma_slow: '26',
      enabled: false,
    });
  });

  it('falls back to the default periods when params are missing', () => {
    expect(toInput({ ...strategy, params: {} })).toEqual({
      symbol: 'BTC/USDT',
      sma_fast: '9',
      sma_slow: '21',
      enabled: false,
    });
  });

  it('builds an upper-cased PUT body and keeps extra params', () => {
    expect(
      toUpdate({ ...valid, symbol: ' eth/usdt ' }, { sma_fast: 9, sma_slow: 21, rsi: 14 }),
    ).toEqual({
      symbol: 'ETH/USDT',
      enabled: true,
      params: { sma_fast: 9, sma_slow: 21, rsi: 14 },
    });
  });
});
