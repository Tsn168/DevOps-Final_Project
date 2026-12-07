import type { ReactNode } from 'react';
import { pnlTone } from './pnlTone';

const TONE_CLASS = {
  positive: 'text-emerald-600',
  negative: 'text-red-600',
  neutral: 'text-slate-900',
} as const;

/** Renders a signed amount, colour-coded by sign. */
export function PnlValue({ value, children }: { value: string; children: ReactNode }) {
  return <span className={TONE_CLASS[pnlTone(value)]}>{children}</span>;
}
