import { useState, type ChangeEvent, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { strategyApi } from '@/app/api';
import type { Signal, Strategy } from '@/app/api/strategy';
import { Button, CheckboxField, TextField, formatDateTime, formatNumber } from '@/components';
import {
  toInput,
  toUpdate,
  validateStrategy,
  type StrategyErrors,
  type StrategyInput,
} from './strategyParams';
import { SignalBadge } from './SignalBadge';

export function StrategySettingsForm({ strategy }: { strategy: Strategy }) {
  const queryClient = useQueryClient();
  const [values, setValues] = useState<StrategyInput>(() => toInput(strategy));
  const [errors, setErrors] = useState<StrategyErrors>({});
  const [runResult, setRunResult] = useState<Signal | null>(null);

  const save = useMutation({
    mutationFn: (input: StrategyInput) =>
      strategyApi.updateStrategy(strategy.id, toUpdate(input, strategy.params)),
    onSuccess: (saved) =>
      queryClient.setQueryData(['strategy', 'strategies'], (current: Strategy[] | undefined) =>
        current?.map((s) => (s.id === saved.id ? saved : s)),
      ),
  });

  const run = useMutation({
    mutationFn: () => strategyApi.runStrategy(strategy.id),
    onMutate: () => setRunResult(null),
    onSuccess: (signal) => {
      setRunResult(signal);
      queryClient.invalidateQueries({ queryKey: ['strategy', 'signals'] });
    },
  });

  const setText =
    (field: 'symbol' | 'sma_fast' | 'sma_slow') => (e: ChangeEvent<HTMLInputElement>) => {
      setValues((v) => ({ ...v, [field]: e.target.value }));
      save.reset();
      run.reset();
    };

  const setEnabled = (e: ChangeEvent<HTMLInputElement>) => {
    setValues((v) => ({ ...v, enabled: e.target.checked }));
    save.reset();
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    const found = validateStrategy(values);
    setErrors(found);
    if (Object.keys(found).length === 0) save.mutate(values);
  };

  return (
    <form onSubmit={onSubmit} noValidate className="space-y-4">
      <TextField
        label="Symbol"
        value={values.symbol}
        onChange={setText('symbol')}
        error={errors.symbol}
        hint="Trading pair, e.g. BTC/USDT"
      />
      <div className="grid grid-cols-2 gap-3">
        <TextField
          label="SMA fast"
          inputMode="numeric"
          value={values.sma_fast}
          onChange={setText('sma_fast')}
          error={errors.sma_fast}
        />
        <TextField
          label="SMA slow"
          inputMode="numeric"
          value={values.sma_slow}
          onChange={setText('sma_slow')}
          error={errors.sma_slow}
        />
      </div>
      <CheckboxField
        label="Enabled"
        hint="Evaluate this strategy automatically on its schedule."
        checked={values.enabled}
        onChange={setEnabled}
      />
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={save.isPending}>
          {save.isPending ? 'Saving…' : 'Save changes'}
        </Button>
        <Button variant="secondary" onClick={() => run.mutate()} disabled={run.isPending}>
          {run.isPending ? 'Running…' : 'Run now'}
        </Button>
      </div>
      {save.isSuccess && (
        <p role="status" className="text-sm text-emerald-600">
          Strategy saved.
        </p>
      )}
      {save.isError && (
        <p role="alert" className="text-sm text-red-600">
          Could not save: {save.error.message}
        </p>
      )}
      {run.isError && (
        <p role="alert" className="text-sm text-red-600">
          Could not run: {run.error.message}
        </p>
      )}
      {runResult && (
        <p role="status" className="flex flex-wrap items-center gap-1 text-sm text-slate-700">
          Run complete: <SignalBadge signal={runResult.signal} /> at {formatNumber(runResult.price)}{' '}
          · {formatDateTime(runResult.created_at)}
        </p>
      )}
    </form>
  );
}
