import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import {
  ChartWrapper,
  DataTable,
  EmptyState,
  ErrorState,
  StatCard,
  TextField,
  formatNumber,
  formatDateTime,
} from '.';

describe('shared components', () => {
  it('DataTable renders headers and rows', () => {
    render(
      <DataTable
        columns={[{ key: 'n', header: 'Name', render: (r: { n: string }) => r.n }]}
        rows={[{ n: 'BTC' }, { n: 'ETH' }]}
        rowKey={(r) => r.n}
      />,
    );
    expect(screen.getByRole('columnheader', { name: 'Name' })).toBeInTheDocument();
    expect(screen.getAllByRole('row')).toHaveLength(3);
  });

  it('ErrorState shows the message and retries', async () => {
    const onRetry = vi.fn();
    render(<ErrorState error={new Error('boom')} onRetry={onRetry} />);
    expect(screen.getByRole('alert')).toHaveTextContent('boom');
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(onRetry).toHaveBeenCalled();
  });

  it('EmptyState, StatCard and ChartWrapper render their content', () => {
    render(
      <>
        <EmptyState message="none" />
        <StatCard label="Equity" value="10,000" tone="positive" hint="USDT" />
        <ChartWrapper title="Equity curve">chart</ChartWrapper>
      </>,
    );
    expect(screen.getByText('none')).toBeInTheDocument();
    expect(screen.getByText('10,000')).toHaveClass('text-emerald-600');
    expect(screen.getByRole('heading', { name: 'Equity curve' })).toBeInTheDocument();
  });

  it('TextField links its label and error message', () => {
    render(<TextField label="Qty" error="Required" defaultValue="" />);
    const input = screen.getByLabelText('Qty');
    expect(input).toHaveAttribute('aria-invalid', 'true');
    expect(input).toHaveAccessibleDescription('Required');
  });

  it('formatters handle null and invalid values', () => {
    expect(formatNumber(null)).toBe('—');
    expect(formatNumber('1234.5')).toBe('1,234.50');
    expect(formatNumber('abc')).toBe('abc');
    expect(formatDateTime('not-a-date')).toBe('not-a-date');
  });
});
