// Strategy Service client (owner: Somnang). Types follow README §3.2;
// refine them once the OpenAPI contract is agreed.
import { get, post, put, query } from './http';

export type SignalType = 'BUY' | 'SELL' | 'HOLD';

export interface Strategy {
  id: string;
  name: string;
  symbol: string;
  enabled: boolean;
  /** Numbers as sent by the dashboard; decimals (e.g. trade_quantity) as strings. */
  params: Record<string, number | string>;
}

export interface Signal {
  id: string;
  strategy_id: string;
  symbol: string;
  signal: SignalType;
  price: string;
  created_at: string;
}

export const strategyApi = {
  listStrategies: () => get<Strategy[]>('/strategy/strategies'),
  updateStrategy: (id: string, body: Partial<Omit<Strategy, 'id'>>) =>
    put<Strategy>(`/strategy/strategies/${encodeURIComponent(id)}`, body),
  listSignals: (params: { symbol?: string } = {}) =>
    get<Signal[]>(`/strategy/signals${query(params)}`),
  runStrategy: (id: string) => post<Signal>(`/strategy/strategies/${encodeURIComponent(id)}/run`),
};
