/** Sign-based tone for money values that arrive as decimal strings. */
export function pnlTone(value: string): 'positive' | 'negative' | 'neutral' {
  const n = Number(value);
  if (!Number.isFinite(n) || n === 0) return 'neutral';
  return n > 0 ? 'positive' : 'negative';
}
