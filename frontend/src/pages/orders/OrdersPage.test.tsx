import { describe, expect, it } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { OrdersPage } from './OrdersPage';
import { mockApi, renderWithProviders } from '@/test/utils';
import type { Order, RiskRules } from '@/app/api/trading';

const filled: Order = {
  id: 'o-1',
  symbol: 'BTC/USDT',
  side: 'BUY',
  quantity: '0.01',
  status: 'FILLED',
  fill_price: '97250.00',
  fee: '0.9725',
  notional: '972.50',
  stop_loss_price: '92387.50',
  reject_reason: null,
  reject_detail: null,
  signal_id: 's-1',
  created_at: '2026-12-01T10:00:00Z',
};

const rejected: Order = {
  ...filled,
  id: 'o-2',
  side: 'SELL',
  status: 'REJECTED',
  fill_price: null,
  fee: null,
  notional: null,
  stop_loss_price: null,
  reject_reason: 'INSUFFICIENT_POSITION',
  reject_detail: 'Holding 0, tried to sell 0.01',
};

const rules: RiskRules = { max_position_pct: '10', stop_loss_pct: '5', max_open_orders: 3 };

describe('OrdersPage', () => {
  it('lists orders with status and rejection reason', async () => {
    mockApi({
      'GET /api/trading/orders': { body: [filled, rejected] },
      'GET /api/trading/risk-rules': { body: rules },
    });
    renderWithProviders(<OrdersPage />);

    const table = await screen.findByRole('table', { name: 'Order history' });
    const rows = within(table).getAllByRole('row');
    expect(rows).toHaveLength(3);
    expect(rows[1]).toHaveTextContent('FILLED');
    expect(rows[1]).toHaveTextContent('97,250.00');
    expect(rows[2]).toHaveTextContent('REJECTED');
    expect(rows[2]).toHaveTextContent('Not enough to sell');
  });

  it('filters by status through the API', async () => {
    const fetchMock = mockApi({
      'GET /api/trading/orders': { body: [filled, rejected] },
      'GET /api/trading/orders?status=REJECTED&limit=100': { body: [rejected] },
      'GET /api/trading/risk-rules': { body: rules },
    });
    renderWithProviders(<OrdersPage />);
    await screen.findByRole('table', { name: 'Order history' });

    await userEvent.selectOptions(screen.getByLabelText('Status'), 'REJECTED');

    await waitFor(() =>
      expect(
        within(screen.getByRole('table', { name: 'Order history' })).getAllByRole('row'),
      ).toHaveLength(2),
    );
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/trading/orders?status=REJECTED&limit=100',
      expect.anything(),
    );
  });

  it('shows empty and error states', async () => {
    mockApi({
      'GET /api/trading/orders': { body: [] },
      'GET /api/trading/risk-rules': { status: 503, body: { detail: 'Trading unavailable' } },
    });
    renderWithProviders(<OrdersPage />);
    expect(await screen.findByText('No orders yet.')).toBeInTheDocument();
    expect(await screen.findByRole('alert')).toHaveTextContent('Trading unavailable');
  });

  it('validates the risk rules form before saving', async () => {
    const fetchMock = mockApi({
      'GET /api/trading/orders': { body: [] },
      'GET /api/trading/risk-rules': { body: rules },
    });
    renderWithProviders(<OrdersPage />);

    const maxPos = await screen.findByLabelText('Max position size (% of equity)');
    await userEvent.clear(maxPos);
    await userEvent.type(maxPos, '150');
    await userEvent.click(screen.getByRole('button', { name: 'Save rules' }));

    expect(screen.getByText('Enter a percentage above 0 and up to 100.')).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalledWith(
      '/api/trading/risk-rules',
      expect.objectContaining({ method: 'PUT' }),
    );
  });

  it('saves valid risk rules with PUT', async () => {
    const fetchMock = mockApi({
      'GET /api/trading/orders': { body: [] },
      'GET /api/trading/risk-rules': { body: rules },
      'PUT /api/trading/risk-rules': (init) => ({ body: JSON.parse(String(init?.body)) }),
    });
    renderWithProviders(<OrdersPage />);

    const maxOpen = await screen.findByLabelText('Max open positions');
    await userEvent.clear(maxOpen);
    await userEvent.type(maxOpen, '5');
    await userEvent.click(screen.getByRole('button', { name: 'Save rules' }));

    expect(await screen.findByText('Risk rules saved.')).toBeInTheDocument();
    const put = fetchMock.mock.calls.find(([, init]) => init?.method === 'PUT');
    expect(JSON.parse(String(put?.[1]?.body))).toEqual({
      max_position_pct: '10',
      stop_loss_pct: '5',
      max_open_orders: 5,
    });
  });

  it('shows the server error when saving fails', async () => {
    mockApi({
      'GET /api/trading/orders': { body: [] },
      'GET /api/trading/risk-rules': { body: rules },
      'PUT /api/trading/risk-rules': { status: 422, body: { detail: 'max_open_orders too high' } },
    });
    renderWithProviders(<OrdersPage />);
    await userEvent.click(await screen.findByRole('button', { name: 'Save rules' }));
    expect(await screen.findByText(/Could not save: max_open_orders too high/)).toBeInTheDocument();
  });
});
