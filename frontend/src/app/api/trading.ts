// Trading Service client (owner: Taingchhay).
// Types match the draft contract in docs/api/trading.openapi.yaml.
import { get, post, put, query } from './http';

export type OrderSide = 'BUY' | 'SELL';
export type OrderStatus = 'FILLED' | 'REJECTED';

export type RejectReason =
  | 'INSUFFICIENT_BALANCE'
  | 'MAX_POSITION_EXCEEDED'
  | 'MAX_OPEN_ORDERS_REACHED'
  | 'INSUFFICIENT_POSITION'
  | 'INVALID_PRICE'
  | 'DEPENDENCY_UNAVAILABLE';

export interface Order {
  id: string;
  symbol: string;
  side: OrderSide;
  quantity: string;
  status: OrderStatus;
  fill_price: string | null;
  fee: string | null;
  notional: string | null;
  stop_loss_price: string | null;
  reject_reason: RejectReason | null;
  reject_detail: string | null;
  signal_id: string | null;
  created_at: string;
}

export interface OrderRequest {
  symbol: string;
  side: OrderSide;
  quantity: string;
  signal_id?: string;
}

export interface RiskRules {
  max_position_pct: string;
  stop_loss_pct: string;
  max_open_orders: number;
}

export const tradingApi = {
  listOrders: (params: { status?: OrderStatus; symbol?: string; limit?: number } = {}) =>
    get<Order[]>(`/trading/orders${query(params)}`),
  getOrder: (id: string) => get<Order>(`/trading/orders/${encodeURIComponent(id)}`),
  placeOrder: (body: OrderRequest) => post<Order>('/trading/orders', body),
  getRiskRules: () => get<RiskRules>('/trading/risk-rules'),
  updateRiskRules: (body: RiskRules) => put<RiskRules>('/trading/risk-rules', body),
};
