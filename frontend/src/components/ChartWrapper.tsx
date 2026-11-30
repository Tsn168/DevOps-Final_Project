import type { ReactNode } from 'react';

/**
 * Card with a title and a fixed-height area for a chart. Page owners render
 * their chart library of choice (Recharts, lightweight-charts) inside it.
 */
export function ChartWrapper({
  title,
  height = 300,
  actions,
  children,
}: {
  title: string;
  height?: number;
  actions?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="rounded-lg border border-slate-200 bg-white p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-sm font-semibold text-slate-700">{title}</h2>
        {actions}
      </div>
      <div style={{ height }}>{children}</div>
    </section>
  );
}
