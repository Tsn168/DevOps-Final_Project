import type { TradeSide } from '@/app/api/portfolio';

const STYLES: Record<TradeSide, string> = {
  BUY: 'bg-emerald-50 text-emerald-700',
  SELL: 'bg-red-50 text-red-700',
};

export function SideBadge({ side }: { side: TradeSide }) {
  return <span className={`rounded px-2 py-0.5 text-xs font-medium ${STYLES[side]}`}>{side}</span>;
}
