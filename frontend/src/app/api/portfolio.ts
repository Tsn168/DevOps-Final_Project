// Portfolio Service client (owner: Rayu). Types follow README §3.4 and the
// shapes the Trading Service reads (backend/services/trading/app/clients.py).
import { get, post, query } from './http';

export type TradeSide = 'BUY' | 'SELL';

/** GET /portfolio/balance returns a single object, not a list. */
export interface Balance {
  currency: string;
  cash: string;
  updated_at: string;
}

export interface Position {
  symbol: string;
  quantity: string;
  avg_entry_price: string;
  mark_price: string;
  unrealized_pnl: string;
  realized_pnl: string;
  /** Where `mark_price` came from; `fallback` means Market Data was unreachable. */
  mark_price_source: 'market_data' | 'fallback';
}

export interface Trade {
  id: string;
  order_id: string;
  symbol: string;
  side: TradeSide;
  quantity: string;
  price: string;
  fee: string;
  created_at: string;
}

export interface Performance {
  equity: string;
  realized_pnl: string;
  /** Realised PnL of fills closed today (UTC), 8-dp decimal string. */
  today_realized_pnl: string;
  unrealized_pnl: string;
  /**
   * Winning-trade percentage in [0, 100], e.g. 62.5 means 62.5 %; `0` when no
   * SELL closed. The Portfolio service always sends a number, but tolerate
   * `null` because the Notification service's model does.
   */
  win_rate: number | null;
  starting_balance: string;
  trades_count: number;
  /** Same mark-price provenance as `Position`; `fallback` flags stale PnL. */
  mark_price_source: 'market_data' | 'fallback';
  updated_at: string;
}

/** Body accepted by POST /portfolio/trades (sent by the Trading Service). */
export interface TradeRecord {
  order_id: string;
  symbol: string;
  side: TradeSide;
  quantity: string;
  price: string;
  fee: string;
}

export interface ResetResult {
  status: 'reset';
}

export const portfolioApi = {
  getBalance: () => get<Balance>('/portfolio/balance'),
  listPositions: () => get<Position[]>('/portfolio/positions'),
  listTrades: (limit?: number, symbol?: string) =>
    get<Trade[]>(`/portfolio/trades${query({ limit, symbol })}`),
  getPerformance: () => get<Performance>('/portfolio/performance'),
  recordTrade: (body: TradeRecord) => post<Trade>('/portfolio/trades', body),
  reset: () => post<ResetResult>('/portfolio/reset'),
};
