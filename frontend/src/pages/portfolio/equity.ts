import type { Trade } from '@/app/api/portfolio';

export interface EquityPoint {
  time: string;
  equity: number;
}

/**
 * There is no /equity-history endpoint yet (future work), so the curve is a
 * cash-flow approximation: it starts from the account's starting balance and
 * walks the recorded trades oldest → newest, applying BUY outflows and SELL
 * inflows (minus fees). It ignores mark-to-market moves while a position is
 * open, so it is labelled "Est. equity" and must not be presented as the real
 * equity series. The chart's own axis labels and point tooltips round these
 * floats to 2 decimals; every authoritative money figure on the page comes
 * from the API's decimal strings, never from this arithmetic.
 */
export function buildEquitySeries(trades: Trade[], startingBalance?: string): EquityPoint[] {
  const ordered = [...trades].sort((a, b) => a.created_at.localeCompare(b.created_at));

  let equity = Number(startingBalance);
  if (!Number.isFinite(equity) || equity === 0) {
    // No usable starting_balance: fall back to the first trade's notional so
    // the curve still starts from a real value instead of an invented one.
    const first = ordered[0];
    equity = first ? Number(first.quantity) * Number(first.price) : 0;
  }

  return ordered.map((trade) => {
    const notional = Number(trade.quantity) * Number(trade.price);
    const fee = Number(trade.fee) || 0;
    equity += trade.side === 'BUY' ? -(notional + fee) : notional - fee;
    return { time: trade.created_at, equity };
  });
}
