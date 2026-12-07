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
                <SelectField
                  label="Interval"
                  value={interval}
                  options={INTERVALS.map((value) => ({ value, label: value }))}
                  onChange={(event) => setInterval(event.target.value)}
                />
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
      aria-label={`${symbol} candlestick chart`}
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
    </svg>
  );
}
