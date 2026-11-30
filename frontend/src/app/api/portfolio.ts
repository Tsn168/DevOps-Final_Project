// Portfolio Service client (owner: Rayu). Types follow README §3.4;
// refine them once the OpenAPI contract is agreed.
import { get, post } from './http';

export interface Balance {
  asset: string;
  free: string;
}

export interface Position {
  symbol: string;
  quantity: string;
  avg_entry_price: string;
  mark_price: string;
  unrealized_pnl: string;
}

export interface Trade {
  id: string;
  order_id: string;
  symbol: string;
  side: 'BUY' | 'SELL';
  quantity: string;
  price: string;
  fee: string;
  created_at: string;
}

export interface Performance {
  equity: string;
  realized_pnl: string;
  unrealized_pnl: string;
  win_rate: number;
}

export const portfolioApi = {
  getBalance: () => get<Balance[]>('/portfolio/balance'),
  listPositions: () => get<Position[]>('/portfolio/positions'),
  listTrades: () => get<Trade[]>('/portfolio/trades'),
  getPerformance: () => get<Performance>('/portfolio/performance'),
  reset: () => post<void>('/portfolio/reset'),
};
