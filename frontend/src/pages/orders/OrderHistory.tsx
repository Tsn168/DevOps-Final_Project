import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { tradingApi } from '@/app/api';
import type { Order, OrderStatus, RejectReason } from '@/app/api/trading';
import {
  DataTable,
  QueryState,
  SelectField,
  formatDateTime,
  formatNumber,
  type Column,
} from '@/components';

const REJECT_REASON_LABELS: Record<RejectReason, string> = {
  INSUFFICIENT_BALANCE: 'Not enough cash',
  MAX_POSITION_EXCEEDED: 'Above max position size',
  MAX_OPEN_ORDERS_REACHED: 'Too many open positions',
  INSUFFICIENT_POSITION: 'Not enough to sell',
  INVALID_PRICE: 'No valid market price',
  DEPENDENCY_UNAVAILABLE: 'Dependent service down',
};

const STATUS_OPTIONS = [
  { value: '', label: 'All' },
  { value: 'FILLED', label: 'Filled' },
  { value: 'REJECTED', label: 'Rejected' },
];

const columns: Column<Order>[] = [
  { key: 'time', header: 'Time', render: (o) => formatDateTime(o.created_at) },
  { key: 'symbol', header: 'Symbol', render: (o) => o.symbol },
  {
    key: 'side',
    header: 'Side',
    render: (o) => (
      <span className={o.side === 'BUY' ? 'text-emerald-600' : 'text-red-600'}>{o.side}</span>
    ),
  },
  { key: 'qty', header: 'Quantity', align: 'right', render: (o) => formatNumber(o.quantity, 6) },
  { key: 'price', header: 'Fill price', align: 'right', render: (o) => formatNumber(o.fill_price) },
  { key: 'fee', header: 'Fee', align: 'right', render: (o) => formatNumber(o.fee, 4) },
  {
    key: 'status',
    header: 'Status',
    render: (o) => (
      <span
        className={`rounded px-2 py-0.5 text-xs font-medium ${o.status === 'FILLED' ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'}`}
      >
        {o.status}
      </span>
    ),
  },
  {
    key: 'reason',
    header: 'Reason',
    render: (o) =>
      o.reject_reason ? (
        <span title={o.reject_detail ?? undefined}>
          {REJECT_REASON_LABELS[o.reject_reason] ?? o.reject_reason}
        </span>
      ) : (
        '—'
      ),
  },
];

export function OrderHistory() {
  const [status, setStatus] = useState<OrderStatus | ''>('');
  const orders = useQuery({
    queryKey: ['trading', 'orders', status],
    queryFn: () => tradingApi.listOrders({ status: status || undefined, limit: 100 }),
  });

  return (
    <section aria-labelledby="order-history-title">
      <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
        <h2 id="order-history-title" className="text-sm font-semibold text-slate-700">
          Order history
        </h2>
        <div className="w-40">
          <SelectField
            label="Status"
            value={status}
            options={STATUS_OPTIONS}
            onChange={(e) => setStatus(e.target.value as OrderStatus | '')}
          />
        </div>
      </div>
      <QueryState query={orders} isEmpty={(d) => d.length === 0} emptyMessage="No orders yet.">
        {(data) => (
          <DataTable caption="Order history" columns={columns} rows={data} rowKey={(o) => o.id} />
        )}
      </QueryState>
    </section>
  );
}
