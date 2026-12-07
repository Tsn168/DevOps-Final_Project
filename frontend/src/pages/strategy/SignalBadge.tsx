import type { SignalType } from '@/app/api/strategy';

const STYLES: Record<SignalType, string> = {
  BUY: 'bg-emerald-50 text-emerald-700',
  SELL: 'bg-red-50 text-red-700',
  HOLD: 'bg-slate-100 text-slate-600',
};

export function SignalBadge({ signal }: { signal: SignalType }) {
  return (
    <span className={`rounded px-2 py-0.5 text-xs font-medium ${STYLES[signal]}`}>{signal}</span>
  );
}
