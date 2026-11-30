import { useQueries } from '@tanstack/react-query';
import { healthApi, SERVICES } from './api';

/** Green / red dot per backend service, based on GET /api/<service>/health. */
export function StatusBar() {
  const results = useQueries({
    queries: SERVICES.map((s) => ({
      queryKey: ['health', s.key],
      queryFn: () => healthApi.check(s.key),
      retry: false,
    })),
  });

  return (
    <div
      aria-label="System status"
      className="flex flex-wrap items-center gap-x-4 gap-y-1 border-b border-slate-200 bg-white px-4 py-2 text-xs md:px-6"
    >
      <span className="font-medium text-slate-500">Services</span>
      {SERVICES.map((service, i) => {
        const r = results[i];
        const state = r.isPending ? 'checking' : r.isSuccess ? 'up' : 'down';
        const dot = { checking: 'bg-slate-300', up: 'bg-emerald-500', down: 'bg-red-500' }[state];
        return (
          <span
            key={service.key}
            className="flex items-center gap-1.5"
            data-testid={`status-${service.key}`}
            data-state={state}
          >
            <span className={`h-2 w-2 rounded-full ${dot}`} aria-hidden="true" />
            <span className="text-slate-700">{service.label}</span>
            <span className="sr-only">{state}</span>
          </span>
        );
      })}
    </div>
  );
}
