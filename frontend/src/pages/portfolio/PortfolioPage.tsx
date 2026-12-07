// Owner: Rayu (README §3.7, B4).
import { useQuery } from '@tanstack/react-query';
import { portfolioApi } from '@/app/api';
import type { Balance, Performance } from '@/app/api/portfolio';
import { PageHeader, QueryState, StatCard, formatDateTime, formatNumber } from '@/components';
import { EquityCurve } from './EquityCurve';
import { PositionsTable } from './PositionsTable';
import { ResetPortfolioButton } from './ResetPortfolioButton';
import { TradeLedger } from './TradeLedger';
import { PnlValue } from './pnl';

export function PortfolioPage() {
  return (
    <>
      <PageHeader
        title="Portfolio"
        description="Virtual balances, open positions and the full trade ledger of the paper account."
        actions={<ResetPortfolioButton />}
      />
      <div className="space-y-6">
        <BalanceCards />
        <div className="grid gap-6 xl:grid-cols-2">
          <PositionsTable />
          <EquityCurve />
        </div>
        <TradeLedger />
      </div>
    </>
  );
}

function BalanceCards() {
  const balance = useQuery({
    queryKey: ['portfolio', 'balance'],
    queryFn: portfolioApi.getBalance,
  });
  const performance = useQuery({
    queryKey: ['portfolio', 'performance'],
    queryFn: portfolioApi.getPerformance,
  });

  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
      <QueryState query={balance}>{(data: Balance) => <CashCard balance={data} />}</QueryState>
      <QueryState query={performance}>
        {(data: Performance) => (
          <>
            <StatCard
              label="Equity"
              value={formatNumber(data.equity)}
              hint={`Started at ${formatNumber(data.starting_balance)}`}
            />
            <StatCard
              label="Realised PnL"
              value={
                <PnlValue value={data.realized_pnl}>{formatNumber(data.realized_pnl)}</PnlValue>
              }
              hint={`${data.trades_count} trades recorded`}
            />
            <StatCard
              label="Unrealised PnL"
              value={
                <PnlValue value={data.unrealized_pnl}>{formatNumber(data.unrealized_pnl)}</PnlValue>
              }
              hint={`Updated ${formatDateTime(data.updated_at)}`}
            />
          </>
        )}
      </QueryState>
    </div>
  );
}

function CashCard({ balance }: { balance: Balance }) {
  return (
    <StatCard
      label={`Cash (${balance.currency})`}
      value={formatNumber(balance.cash)}
      hint={`Updated ${formatDateTime(balance.updated_at)}`}
    />
  );
}
