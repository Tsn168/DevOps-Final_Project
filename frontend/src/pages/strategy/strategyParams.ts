import type { Strategy } from '@/app/api/strategy';

/** Defaults match the SMA crossover example in the README (§4.2). */
export const DEFAULT_SMA_FAST = 9;
export const DEFAULT_SMA_SLOW = 21;

export interface StrategyInput {
  symbol: string;
  sma_fast: string;
  sma_slow: string;
  enabled: boolean;
}

export type StrategyErrors = Partial<Record<'symbol' | 'sma_fast' | 'sma_slow', string>>;

// ccxt-style pair, e.g. BTC/USDT.
const SYMBOL_PATTERN = /^[A-Z0-9]{2,15}\/[A-Z0-9]{2,15}$/;

export function toInput(strategy: Strategy): StrategyInput {
  return {
    symbol: strategy.symbol,
    sma_fast: String(strategy.params.sma_fast ?? DEFAULT_SMA_FAST),
    sma_slow: String(strategy.params.sma_slow ?? DEFAULT_SMA_SLOW),
    enabled: strategy.enabled,
  };
}

export function validateStrategy(input: StrategyInput): StrategyErrors {
  const errors: StrategyErrors = {};

  if (!SYMBOL_PATTERN.test(input.symbol.trim().toUpperCase())) {
    errors.symbol = 'Use exchange format, e.g. BTC/USDT.';
  }

  const fast = Number(input.sma_fast);
  if (!/^\d+$/.test(input.sma_fast.trim()) || fast < 2 || fast > 200) {
    errors.sma_fast = 'Enter a whole number from 2 to 200.';
  }

  const slow = Number(input.sma_slow);
  if (!/^\d+$/.test(input.sma_slow.trim()) || slow < 3 || slow > 500) {
    errors.sma_slow = 'Enter a whole number from 3 to 500.';
  } else if (!errors.sma_fast && slow <= fast) {
    errors.sma_slow = 'SMA slow must be greater than SMA fast.';
  }

  return errors;
}

/**
 * Builds the PUT body. Extra params (e.g. an RSI period set by the service)
 * are preserved so this page doesn't drop configuration it doesn't render.
 */
export function toUpdate(
  input: StrategyInput,
  params: Record<string, number | string>,
): Partial<Omit<Strategy, 'id'>> {
  return {
    symbol: input.symbol.trim().toUpperCase(),
    enabled: input.enabled,
    params: {
      ...params,
      sma_fast: Number(input.sma_fast),
      sma_slow: Number(input.sma_slow),
    },
  };
}
