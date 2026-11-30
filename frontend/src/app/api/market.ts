// Market Data Service client (owner: Inike). Types follow README §3.1;
// refine them once the OpenAPI contract is agreed.
import { get, query } from './http';

export interface Price {
  symbol: string;
  price: string;
  timestamp: string;
  cached?: boolean;
}

export interface Candle {
  timestamp: string;
  open: string;
  high: string;
  low: string;
  close: string;
  volume: string;
}

export const marketApi = {
  listSymbols: () => get<string[]>('/market/symbols'),
  getPrice: (symbol: string) => get<Price>(`/market/prices/${encodeURIComponent(symbol)}`),
  getCandles: (symbol: string, params: { interval?: string; limit?: number } = {}) =>
    get<Candle[]>(`/market/candles/${encodeURIComponent(symbol)}${query(params)}`),
};
