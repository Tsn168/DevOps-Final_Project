// Owner: Somnang (README B2).
import { useQuery } from '@tanstack/react-query';
import { strategyApi } from '@/app/api';
import type { Strategy } from '@/app/api/strategy';
import { PageHeader, QueryState } from '@/components';
import { SignalHistory } from './SignalHistory';
import { StrategySettingsForm } from './StrategySettingsForm';

export function StrategyPage() {
  const strategies = useQuery({
    queryKey: ['strategy', 'strategies'],
    queryFn: strategyApi.listStrategies,
    refetchInterval: false, // don't overwrite the form while the user edits it
  });

  return (
    <>
      <PageHeader
        title="Strategy"
        description="Configure the SMA crossover strategy and inspect the signals it generates."
      />
      <div className="grid gap-6 xl:grid-cols-[20rem_1fr]">
        <section aria-labelledby="strategy-settings-title">
          <h2 id="strategy-settings-title" className="mb-3 text-sm font-semibold text-slate-700">
            Strategies
          </h2>
          <QueryState
            query={strategies}
            isEmpty={(d) => d.length === 0}
            emptyMessage="No strategies configured."
          >
            {(data) => (
              <div className="space-y-4">
                {data.map((strategy) => (
                  <StrategyCard key={strategy.id} strategy={strategy} />
                ))}
              </div>
            )}
          </QueryState>
        </section>
        <SignalHistory />
      </div>
    </>
  );
}

function StrategyCard({ strategy }: { strategy: Strategy }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="mb-3">
        <h3 className="text-sm font-semibold text-slate-900">{strategy.name}</h3>
        <p className="text-xs text-slate-500">
          {strategy.symbol} · {strategy.enabled ? 'enabled' : 'disabled'}
        </p>
      </div>
      <StrategySettingsForm strategy={strategy} />
    </div>
  );
}
