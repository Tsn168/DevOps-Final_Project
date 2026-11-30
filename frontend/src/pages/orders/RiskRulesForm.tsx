import { useState, type ChangeEvent, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { tradingApi } from '@/app/api';
import type { RiskRules } from '@/app/api/trading';
import { Button, QueryState, TextField } from '@/components';
import {
  toInput,
  toRiskRules,
  validateRiskRules,
  type RiskRulesErrors,
  type RiskRulesInput,
} from './riskRules';

export function RiskRulesForm() {
  const rules = useQuery({
    queryKey: ['trading', 'risk-rules'],
    queryFn: tradingApi.getRiskRules,
    refetchInterval: false, // don't overwrite the form while the user edits it
  });

  return (
    <section
      aria-labelledby="risk-rules-title"
      className="rounded-lg border border-slate-200 bg-white p-4"
    >
      <h2 id="risk-rules-title" className="mb-3 text-sm font-semibold text-slate-700">
        Risk rules
      </h2>
      <QueryState query={rules}>{(data) => <RiskRulesEditor initial={data} />}</QueryState>
    </section>
  );
}

function RiskRulesEditor({ initial }: { initial: RiskRules }) {
  const queryClient = useQueryClient();
  const [values, setValues] = useState<RiskRulesInput>(() => toInput(initial));
  const [errors, setErrors] = useState<RiskRulesErrors>({});

  const save = useMutation({
    mutationFn: tradingApi.updateRiskRules,
    onSuccess: (saved) => queryClient.setQueryData(['trading', 'risk-rules'], saved),
  });

  const set = (field: keyof RiskRulesInput) => (e: ChangeEvent<HTMLInputElement>) => {
    setValues((v) => ({ ...v, [field]: e.target.value }));
    save.reset();
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    const found = validateRiskRules(values);
    setErrors(found);
    if (Object.keys(found).length === 0) save.mutate(toRiskRules(values));
  };

  return (
    <form onSubmit={onSubmit} noValidate className="space-y-4">
      <TextField
        label="Max position size (% of equity)"
        inputMode="decimal"
        value={values.max_position_pct}
        onChange={set('max_position_pct')}
        error={errors.max_position_pct}
      />
      <TextField
        label="Stop-loss (% below entry)"
        inputMode="decimal"
        value={values.stop_loss_pct}
        onChange={set('stop_loss_pct')}
        error={errors.stop_loss_pct}
      />
      <TextField
        label="Max open positions"
        inputMode="numeric"
        value={values.max_open_orders}
        onChange={set('max_open_orders')}
        error={errors.max_open_orders}
      />
      <Button type="submit" disabled={save.isPending}>
        {save.isPending ? 'Saving…' : 'Save rules'}
      </Button>
      {save.isSuccess && (
        <p role="status" className="text-sm text-emerald-600">
          Risk rules saved.
        </p>
      )}
      {save.isError && (
        <p role="alert" className="text-sm text-red-600">
          Could not save: {save.error.message}
        </p>
      )}
    </form>
  );
}
