import { describe, expect, it } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { App } from './App';
import { mockApi, renderWithProviders } from '@/test/utils';

describe('App shell', () => {
  it('shows navigation for every page and switches pages', async () => {
    mockApi({});
    renderWithProviders(<App />);

    const nav = screen.getByRole('navigation', { name: 'Main' });
    for (const label of [
      'Overview',
      'Market',
      'Strategy',
      'Orders & Risk',
      'Portfolio',
      'Notifications',
    ]) {
      expect(nav).toHaveTextContent(label);
    }

    await userEvent.click(screen.getByRole('link', { name: 'Market' }));
    expect(screen.getByRole('heading', { name: 'Market' })).toBeInTheDocument();
  });

  it('shows a not-found message for unknown routes', () => {
    mockApi({});
    renderWithProviders(<App />, { route: '/nope' });
    expect(screen.getByText('Page not found.')).toBeInTheDocument();
  });

  it('marks services up or down in the status bar', async () => {
    mockApi({
      'GET /api/trading/health': { body: { status: 'ok' } },
      'GET /api/market/health': { status: 503, body: { detail: 'down' } },
    });
    renderWithProviders(<App />);

    await waitFor(() =>
      expect(screen.getByTestId('status-trading')).toHaveAttribute('data-state', 'up'),
    );
    await waitFor(() =>
      expect(screen.getByTestId('status-market')).toHaveAttribute('data-state', 'down'),
    );
  });
});
