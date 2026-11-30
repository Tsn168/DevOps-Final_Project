import { QueryClient } from '@tanstack/react-query';

/** How often pages re-fetch live data (ms). */
export const POLL_INTERVAL_MS = 5_000;

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: {
        refetchInterval: POLL_INTERVAL_MS,
        refetchOnWindowFocus: true,
        retry: 1,
        staleTime: 2_000,
      },
    },
  });
}
