import type { RiskRules } from '@/app/api/trading';

export interface RiskRulesInput {
  max_position_pct: string;
  stop_loss_pct: string;
  max_open_orders: string;
}

export type RiskRulesErrors = Partial<Record<keyof RiskRulesInput, string>>;

/** Same limits the Trading Service enforces server-side (RiskRules model). */
export function validateRiskRules(input: RiskRulesInput): RiskRulesErrors {
  const errors: RiskRulesErrors = {};

  const maxPos = Number(input.max_position_pct);
  if (
    input.max_position_pct.trim() === '' ||
    !Number.isFinite(maxPos) ||
    maxPos <= 0 ||
    maxPos > 100
  ) {
    errors.max_position_pct = 'Enter a percentage above 0 and up to 100.';
  }

  const stopLoss = Number(input.stop_loss_pct);
  if (
    input.stop_loss_pct.trim() === '' ||
    !Number.isFinite(stopLoss) ||
    stopLoss <= 0 ||
    stopLoss >= 100
  ) {
    errors.stop_loss_pct = 'Enter a percentage above 0 and below 100.';
  }

  const maxOpen = Number(input.max_open_orders);
  if (!/^\d+$/.test(input.max_open_orders.trim()) || maxOpen < 1 || maxOpen > 100) {
    errors.max_open_orders = 'Enter a whole number from 1 to 100.';
  }

  return errors;
}

export function toRiskRules(input: RiskRulesInput): RiskRules {
  return {
    max_position_pct: input.max_position_pct.trim(),
    stop_loss_pct: input.stop_loss_pct.trim(),
    max_open_orders: Number(input.max_open_orders),
  };
}

export function toInput(rules: RiskRules): RiskRulesInput {
  return {
    max_position_pct: String(rules.max_position_pct),
    stop_loss_pct: String(rules.stop_loss_pct),
    max_open_orders: String(rules.max_open_orders),
  };
}
