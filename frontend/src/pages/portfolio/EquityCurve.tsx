import { useQuery } from '@tanstack/react-query';
import { portfolioApi } from '@/app/api';
import { ChartWrapper, QueryState, formatNumber } from '@/components';
import { buildEquitySeries, type EquityPoint } from './equity';

export function EquityCurve() {
  const performance = useQuery({
    queryKey: ['portfolio', 'performance'],
    queryFn: portfolioApi.getPerformance,
  });
  const trades = useQuery({
    queryKey: ['portfolio', 'trades', 200],
    queryFn: () => portfolioApi.listTrades(200),
  });

  return (
    <ChartWrapper title="Est. equity">
      <QueryState query={performance}>
        {(perf) => (
          <QueryState
            query={trades}
            isEmpty={(data) => data.length < 2}
            emptyMessage="At least two trades are needed to plot a curve."
          >
            {(data) => <EquityChart series={buildEquitySeries(data, perf.starting_balance)} />}
          </QueryState>
        )}
      </QueryState>
    </ChartWrapper>
  );
}

function EquityChart({ series }: { series: EquityPoint[] }) {
  // Defensive: Math.min(...[]) is Infinity, which would poison every y coord.
  // EquityCurve only renders with >= 2 points, but keep this local guarantee.
  if (series.length === 0) return null;
  const values = series.map((point) => point.equity);
  const min = Math.min(...values);
  const max = Math.max(...values);
  const spread = max - min || 1;
  const width = 800;
  const height = 240;
  const padX = 48;
  const padY = 16;
  const plotWidth = width - padX - 12;
  const plotHeight = height - padY * 2;
  const x = (index: number) =>
    padX + (series.length === 1 ? plotWidth / 2 : (index / (series.length - 1)) * plotWidth);
  const y = (value: number) => padY + ((max - value) / spread) * plotHeight;
  const line = series.map((point, index) => `${x(index)},${y(point.equity)}`).join(' ');
  const first = series[0];
  const last = series[series.length - 1];

  return (
    <>
      <p className="sr-only">
        Estimated equity from {formatNumber(first.equity)} on {first.time} to{' '}
        {formatNumber(last.equity)} on {last.time}, across {series.length} trades. This is a
        cash-flow approximation, not mark-to-market equity.
      </p>
      <svg
        role="img"
        aria-label="Estimated equity curve across recorded trades"
        className="h-full w-full"
        viewBox={`0 0 ${width} ${height}`}
        preserveAspectRatio="none"
      >
        <line x1={padX} y1={height - padY} x2={width - 12} y2={height - padY} stroke="#cbd5e1" />
        <text x="4" y={padY + 4} className="fill-slate-400" fontSize="10">
          {formatNumber(max)}
        </text>
        <text x="4" y={height - padY} className="fill-slate-400" fontSize="10">
          {formatNumber(min)}
        </text>
        <polyline
          points={line}
          fill="none"
          stroke="#0284c7"
          strokeWidth="2"
          vectorEffect="non-scaling-stroke"
        />
        {series.map((point, index) => (
          <circle
            key={`${point.time}-${index}`}
            cx={x(index)}
            cy={y(point.equity)}
            r="2"
            fill="#0284c7"
          >
            <title>
              {point.time} · {formatNumber(point.equity)}
            </title>
          </circle>
        ))}
      </svg>
    </>
  );
}
