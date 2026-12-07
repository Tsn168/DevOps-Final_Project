// Owner: Rayu (README §3.7, B4).
import { useQuery } from '@tanstack/react-query';
import type { UseQueryResult } from '@tanstack/react-query';
import { portfolioApi, strategyApi } from '@/app/api';
import type { Performance, Trade } from '@/app/api/portfolio';
import type { Strategy } from '@/app/api/strategy';
import {
  DataTable,
  PageHeader,
  QueryState,
  StatCard,
  formatDateTime,
  formatNumber,
  type Column,
} from '@/components';
import { SideBadge } from './SideBadge';

const tradeColumns: Column<Trade>[] = [
  { key: 'time', header: 'Time', render: (t) => formatDateTime(t.created_at) },
  { key: 'symbol', header: 'Symbol', render: (t) => t.symbol },
  { key: 'side', header: 'Side', render: (t) => <SideBadge side={t.side} /> },
  { key: 'qty', header: 'Quantity', align: 'right', render: (t) => formatNumber(t.quantity, 6) },
  { key: 'price', header: 'Price', align: 'right', render: (t) => formatNumber(t.price) },
];

/** Positive/negative/neutral tone for a decimal string, for colour only. */
function tone(value: string): 'positive' | 'negative' | 'neutral' {
  const n = Number(value);
  if (!Number.isFinite(n) || n === 0) return 'neutral';
  return n > 0 ? 'positive' : 'negative';
}

export function OverviewPage() {
  const performance = useQuery({
    queryKey: ['portfolio', 'performance'],
    queryFn: portfolioApi.getPerformance,
  });
  // Separate queries so a Portfolio outage still renders the bot status.
  const trades = useQuery({
    queryKey: ['portfolio', 'trades', 5],
    queryFn: () => portfolioApi.listTrades(5),
  });
  const strategies = useQuery({
    queryKey: ['strategy', 'strategies'],
    queryFn: strategyApi.listStrategies,
  });

  return (
    <>
      <PageHeader
        title="Overview"
        description="Live snapshot of the paper-trading account and the bot's status."
      />
      <div className="space-y-6">
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <QueryState query={performance}>
            {(data) => (
              <>
                <StatCard
                  label="Equity"
                  value={formatNumber(data.equity)}
                  hint={`Started at ${formatNumber(data.starting_balance)}`}
                />
                <TodayPnlCard performance={data} />
                <StatCard
                  label="Win rate"
                  value={
                    data.win_rate === null || data.win_rate === undefined
                      ? '—'
                      : `${formatNumber(data.win_rate, 1)}%`
                  }
                  hint={`${data.trades_count} trades recorded`}
                />
              </>
            )}
          </QueryState>
          <BotStatusCard strategies={strategies} />
        </div>
        <section aria-labelledby="recent-trades-title">
          <h2 id="recent-trades-title" className="mb-3 text-sm font-semibold text-slate-700">
            Last 5 trades
          </h2>
          <QueryState
            query={trades}
            isEmpty={(data) => data.length === 0}
            emptyMessage="No trades yet."
          >
            {(data) => (
              <DataTable
                caption="Last 5 trades"
                columns={tradeColumns}
                rows={data.slice(0, 5)}
                rowKey={(t) => t.id}
              />
            )}
          </QueryState>
        </section>
      </div>
    </>
  );
}

/**
 * README §3.7 headline: "today's PnL". The Portfolio service sends the
 * realised PnL of fills closed today (UTC) as a decimal string; a missing or
 * malformed value renders "—" rather than "NaN".
 */
function TodayPnlCard({ performance }: { performance: Performance }) {
  const raw: string | null | undefined = performance.today_realized_pnl;
  const today = raw === null || raw === undefined || raw === '' ? Number.NaN : Number(raw);
  return (
    <StatCard
      label="Today's PnL"
      value={Number.isFinite(today) ? formatNumber(today) : '—'}
      tone={tone(String(today))}
      hint={`Realised today (UTC) · all-time realised ${formatNumber(performance.realized_pnl)}`}
    />
  );
}

function BotStatusCard({ strategies }: { strategies: UseQueryResult<Strategy[]> }) {
  return (
    <QueryState
      query={strategies}
      isEmpty={(data) => data.length === 0}
      emptyMessage="No strategies configured."
    >
      {(data) => {
        const enabled = data.filter((strategy) => strategy.enabled).length;
        const running = enabled > 0;
        return (
          <StatCard
            label="Bot status"
            value={running ? 'Running' : 'Stopped'}
            tone={running ? 'positive' : 'negative'}
            hint={`${enabled} of ${data.length} strategies enabled`}
          />
        );
      }}
    </QueryState>
  );
}
