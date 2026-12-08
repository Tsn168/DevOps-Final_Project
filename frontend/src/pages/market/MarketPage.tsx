import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { marketApi } from '@/app/api';
import type { Candle } from '@/app/api/market';
import {
  ChartWrapper,
  EmptyState,
  PageHeader,
  QueryState,
  SelectField,
  StatCard,
  formatDateTime,
  formatNumber,
} from '@/components';

const INTERVALS = ['1m', '5m', '15m', '1h', '4h', '1d'];
const FAST_SMA_PERIOD = 9;
const SLOW_SMA_PERIOD = 21;

export function MarketPage() {
  const [selectedSymbol, setSelectedSymbol] = useState('');
  const [interval, setInterval] = useState('1m');
  const symbols = useQuery({
    queryKey: ['market', 'symbols'],
    queryFn: marketApi.listSymbols,
  });
  const symbol = selectedSymbol || symbols.data?.[0] || '';
  const price = useQuery({
    queryKey: ['market', 'price', symbol],
    queryFn: () => marketApi.getPrice(symbol),
    enabled: Boolean(symbol),
  });
  const candles = useQuery({
    queryKey: ['market', 'candles', symbol, interval],
    queryFn: () => marketApi.getCandles(symbol, { interval, limit: 100 }),
    enabled: Boolean(symbol),
  });

  return (
    <>
      <PageHeader
        title="Market"
        description="Live exchange prices and recent OHLCV candles. Prices may be cached while Binance is unavailable."
      />
      <QueryState
        query={symbols}
        isEmpty={(data) => data.length === 0}
        emptyMessage="No trading pairs are configured."
      >
        {(availableSymbols) => (
          <div className="space-y-6">
            <div className="grid gap-4 md:grid-cols-2">
              <SelectField
                label="Trading pair"
                value={symbol}
                options={availableSymbols.map((item) => ({ value: item, label: item }))}
                onChange={(event) => setSelectedSymbol(event.target.value)}
              />
              <QueryState query={price}>
                {(latest) => (
                  <StatCard
                    label={`${latest.symbol} latest price`}
                    value={formatNumber(latest.price)}
                    hint={
                      <>
                        Updated {formatDateTime(latest.timestamp)}
                        {latest.cached && (
                          <span className="ml-2 font-medium text-amber-700">Cached</span>
                        )}
                      </>
                    }
                  />
                )}
              </QueryState>
            </div>
            <ChartWrapper
              title={`${symbol} · ${interval} candles`}
              actions={
                <div className="flex flex-wrap items-end gap-3">
                  <div className="flex items-center gap-2 text-xs">
                    <span className="inline-block h-0.5 w-4 bg-sky-600" />
                    <span>SMA {FAST_SMA_PERIOD}</span>
                    <span className="ml-1 inline-block h-0.5 w-4 bg-amber-500" />
                    <span>SMA {SLOW_SMA_PERIOD}</span>
                  </div>
                  <SelectField
                    label="Interval"
                    value={interval}
                    options={INTERVALS.map((value) => ({ value, label: value }))}
                    onChange={(event) => setInterval(event.target.value)}
                  />
                </div>
              }
            >
              <QueryState
                query={candles}
                isEmpty={(data) => data.length === 0}
                emptyMessage="No candle data is available yet."
              >
                {(data) => <CandlestickChart candles={data} symbol={symbol} />}
              </QueryState>
            </ChartWrapper>
          </div>
        )}
      </QueryState>
    </>
  );
}

function CandlestickChart({ candles, symbol }: { candles: Candle[]; symbol: string }) {
  if (candles.length === 0) return <EmptyState message="No candle data is available yet." />;

  const fastSma = calculateSma(candles, FAST_SMA_PERIOD);
  const slowSma = calculateSma(candles, SLOW_SMA_PERIOD);
  const low = Math.min(...candles.map((candle) => Number(candle.low)));
  const high = Math.max(...candles.map((candle) => Number(candle.high)));
  const spread = high - low || 1;
  const plotTop = 12;
  const plotHeight = 210;
  const xStep = 760 / candles.length;
  const y = (value: string) => plotTop + ((high - Number(value)) / spread) * plotHeight;
  const bodyWidth = Math.max(2, Math.min(7, xStep * 0.65));

  return (
    <svg
      role="img"
      aria-label={`${symbol} candlestick chart with SMA ${FAST_SMA_PERIOD} and SMA ${SLOW_SMA_PERIOD}`}
      className="h-full w-full"
      viewBox="0 0 800 240"
      preserveAspectRatio="none"
    >
      <line x1="20" y1="226" x2="780" y2="226" stroke="#cbd5e1" />
      {candles.map((candle, index) => {
        const x = 20 + index * xStep + xStep / 2;
        const openY = y(candle.open);
        const closeY = y(candle.close);
        const rising = Number(candle.close) >= Number(candle.open);
        const color = rising ? '#059669' : '#dc2626';
        return (
          <g key={`${candle.timestamp}-${index}`}>
            <line
              x1={x}
              y1={y(candle.high)}
              x2={x}
              y2={y(candle.low)}
              stroke={color}
              strokeWidth="1.5"
            />
            <rect
              x={x - bodyWidth / 2}
              y={Math.min(openY, closeY)}
              width={bodyWidth}
              height={Math.max(1, Math.abs(openY - closeY))}
              fill={color}
              rx="0.5"
            >
              <title>
                {formatDateTime(candle.timestamp)} · O {candle.open} H {candle.high} L {candle.low}{' '}
                C {candle.close} · volume {candle.volume}
              </title>
            </rect>
          </g>
        );
      })}
      <polyline
        data-testid="sma-fast-line"
        aria-label={`SMA ${FAST_SMA_PERIOD}`}
        fill="none"
        stroke="#0284c7"
        strokeWidth="2"
        points={smaPoints(fastSma, xStep, y)}
      />
      <polyline
        data-testid="sma-slow-line"
        aria-label={`SMA ${SLOW_SMA_PERIOD}`}
        fill="none"
        stroke="#f59e0b"
        strokeWidth="2"
        points={smaPoints(slowSma, xStep, y)}
      />
    </svg>
  );
}

function calculateSma(candles: Candle[], period: number): (number | undefined)[] {
  let sum = 0;
  return candles.map((candle, index) => {
    sum += Number(candle.close);
    if (index >= period) sum -= Number(candles[index - period].close);
    return index >= period - 1 ? sum / period : undefined;
  });
}

function smaPoints(
  values: (number | undefined)[],
  xStep: number,
  y: (value: string) => number,
): string {
  return values
    .map((value, index) =>
      value === undefined ? undefined : `${20 + index * xStep + xStep / 2},${y(String(value))}`,
    )
    .filter((point): point is string => point !== undefined)
    .join(' ');
}
