import { describe, expect, it } from 'vitest';
import { toInput, toRiskRules, validateRiskRules } from './riskRules';

const valid = { max_position_pct: '10', stop_loss_pct: '5', max_open_orders: '3' };

describe('validateRiskRules', () => {
  it('accepts valid values', () => {
    expect(validateRiskRules(valid)).toEqual({});
  });

  it.each([
    ['max_position_pct', '0'],
    ['max_position_pct', '100.1'],
    ['max_position_pct', ''],
    ['stop_loss_pct', '100'],
    ['stop_loss_pct', '-1'],
    ['max_open_orders', '0'],
    ['max_open_orders', '2.5'],
    ['max_open_orders', '101'],
  ])('rejects %s = %s', (field, value) => {
    expect(validateRiskRules({ ...valid, [field]: value })).toHaveProperty(field);
  });

  it('converts between API and form values', () => {
    const rules = toRiskRules({ ...valid, max_position_pct: ' 12.5 ' });
    expect(rules).toEqual({ max_position_pct: '12.5', stop_loss_pct: '5', max_open_orders: 3 });
    expect(toInput(rules)).toEqual({ ...valid, max_position_pct: '12.5' });
  });
});
