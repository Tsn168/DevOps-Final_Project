import { useQuery } from '@tanstack/react-query';
import { strategyApi } from '@/app/api';
import type { Signal } from '@/app/api/strategy';
import { DataTable, QueryState, formatDateTime, formatNumber, type Column } from '@/components';
import { SignalBadge } from './SignalBadge';

const columns: Column<Signal>[] = [
  { key: 'time', header: 'Time', render: (s) => formatDateTime(s.created_at) },
  { key: 'symbol', header: 'Symbol', render: (s) => s.symbol },
  { key: 'signal', header: 'Signal', render: (s) => <SignalBadge signal={s.signal} /> },
  { key: 'price', header: 'Price', align: 'right', render: (s) => formatNumber(s.price) },
];

export function SignalHistory() {
  const signals = useQuery({
    queryKey: ['strategy', 'signals'],
    queryFn: () => strategyApi.listSignals(),
  });

  return (
    <section aria-labelledby="signal-history-title">
      <h2 id="signal-history-title" className="mb-3 text-sm font-semibold text-slate-700">
        Signal history
      </h2>
      <QueryState query={signals} isEmpty={(d) => d.length === 0} emptyMessage="No signals yet.">
        {(data) => (
          <DataTable
            caption="Signal history"
            columns={columns}
            rows={[...data].sort((a, b) => b.created_at.localeCompare(a.created_at))}
            rowKey={(s) => s.id}
          />
        )}
      </QueryState>
    </section>
  );
}
