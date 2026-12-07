import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { portfolioApi } from '@/app/api';
import { Button } from '@/components';

/**
 * Resetting wipes the demo ledger, so it takes two clicks: the first opens an
 * inline confirmation, the second sends POST /portfolio/reset. On success all
 * Portfolio queries are invalidated so every region on the page refetches.
 */
export function ResetPortfolioButton() {
  const queryClient = useQueryClient();
  const [confirming, setConfirming] = useState(false);

  const reset = useMutation({
    mutationFn: () => portfolioApi.reset(),
    onSuccess: () => {
      setConfirming(false);
      void queryClient.invalidateQueries({ queryKey: ['portfolio'] });
    },
  });

  if (!confirming) {
    return (
      <div className="space-y-2">
        <Button variant="secondary" onClick={() => setConfirming(true)}>
          Reset portfolio
        </Button>
        {reset.isSuccess && (
          <p role="status" className="text-sm text-emerald-600">
            Portfolio reset.
          </p>
        )}
        {reset.isError && (
          <p role="alert" className="text-sm text-red-600">
            Could not reset: {reset.error.message}
          </p>
        )}
      </div>
    );
  }

  return (
    <div className="space-y-2">
      <p className="text-sm text-slate-700">
        This clears all positions and trades and restores the starting balance.
      </p>
      <div className="flex flex-wrap gap-2">
        <Button
          onClick={() => reset.mutate()}
          disabled={reset.isPending}
          className="!bg-red-600 hover:!bg-red-700 disabled:!bg-red-300"
        >
          {reset.isPending ? 'Resetting…' : 'Confirm reset'}
        </Button>
        <Button
          variant="secondary"
          onClick={() => {
            setConfirming(false);
            reset.reset();
          }}
          disabled={reset.isPending}
        >
          Cancel
        </Button>
      </div>
      {reset.isError && (
        <p role="alert" className="text-sm text-red-600">
          Could not reset: {reset.error.message}
        </p>
      )}
    </div>
  );
}
