import { useQuery } from '@tanstack/react-query';
import { portfolioApi } from '@/app/api';
import type { Position } from '@/app/api/portfolio';
import { DataTable, QueryState, formatNumber, type Column } from '@/components';
import { PnlValue } from './pnl';

function MarkPrice({ position }: { position: Position }) {
  const stale = position.mark_price_source === 'fallback';
  return (
    <span>
      {formatNumber(position.mark_price)}
      {stale && (
        <span
          className="ml-1 text-xs font-medium text-amber-600"
          title="Market Data unavailable — marked at average entry price"
        >
          stale
        </span>
      )}
    </span>
  );
}

const columns: Column<Position>[] = [
  { key: 'symbol', header: 'Symbol', render: (p) => p.symbol },
  { key: 'qty', header: 'Quantity', align: 'right', render: (p) => formatNumber(p.quantity, 6) },
  {
    key: 'avg',
    header: 'Avg entry',
    align: 'right',
    render: (p) => formatNumber(p.avg_entry_price),
  },
  { key: 'mark', header: 'Mark price', align: 'right', render: (p) => <MarkPrice position={p} /> },
  {
    key: 'pnl',
    header: 'Unrealised PnL',
    align: 'right',
    render: (p) => <PnlValue value={p.unrealized_pnl}>{formatNumber(p.unrealized_pnl)}</PnlValue>,
  },
];

export function PositionsTable() {
  const positions = useQuery({
    queryKey: ['portfolio', 'positions'],
    queryFn: portfolioApi.listPositions,
  });

  return (
    <section aria-labelledby="positions-title">
      <h2 id="positions-title" className="mb-3 text-sm font-semibold text-slate-700">
        Open positions
      </h2>
      <QueryState
        query={positions}
        isEmpty={(data) => data.length === 0}
        emptyMessage="No open positions."
      >
        {(data) => (
          <DataTable
            caption="Open positions"
            columns={columns}
            rows={data}
            rowKey={(p) => p.symbol}
          />
        )}
      </QueryState>
    </section>
  );
}
