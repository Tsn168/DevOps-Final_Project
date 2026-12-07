import { useQuery } from '@tanstack/react-query';
import { portfolioApi } from '@/app/api';
import type { Trade, TradeSide } from '@/app/api/portfolio';
import { DataTable, QueryState, formatDateTime, formatNumber, type Column } from '@/components';

const SIDE_STYLES: Record<TradeSide, string> = {
  BUY: 'bg-emerald-50 text-emerald-700',
  SELL: 'bg-red-50 text-red-700',
};

const columns: Column<Trade>[] = [
  { key: 'time', header: 'Time', render: (t) => formatDateTime(t.created_at) },
  { key: 'symbol', header: 'Symbol', render: (t) => t.symbol },
  {
    key: 'side',
    header: 'Side',
    render: (t) => (
      <span className={`rounded px-2 py-0.5 text-xs font-medium ${SIDE_STYLES[t.side]}`}>
        {t.side}
      </span>
    ),
  },
  { key: 'qty', header: 'Quantity', align: 'right', render: (t) => formatNumber(t.quantity, 6) },
  { key: 'price', header: 'Price', align: 'right', render: (t) => formatNumber(t.price) },
  { key: 'fee', header: 'Fee', align: 'right', render: (t) => formatNumber(t.fee, 4) },
];

export function TradeLedger() {
  const trades = useQuery({
    queryKey: ['portfolio', 'trades', 200],
    queryFn: () => portfolioApi.listTrades(200),
  });

  return (
    <section aria-labelledby="trade-ledger-title">
      <h2 id="trade-ledger-title" className="mb-3 text-sm font-semibold text-slate-700">
        Trade ledger
      </h2>
      <QueryState
        query={trades}
        isEmpty={(data) => data.length === 0}
        emptyMessage="No trades recorded yet."
      >
        {(data) => (
          // The API returns newest first; sort defensively so the ledger always is.
          <DataTable
            caption="Trade ledger"
            columns={columns}
            rows={[...data].sort((a, b) => b.created_at.localeCompare(a.created_at))}
            rowKey={(t) => t.id}
          />
        )}
      </QueryState>
    </section>
  );
}
