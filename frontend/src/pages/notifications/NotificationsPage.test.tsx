import { describe, expect, it } from 'vitest';
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { NotificationsPage } from './NotificationsPage';
import { mockApi, renderWithProviders } from '@/test/utils';
import type { Notification, NotificationSettings } from '@/app/api/notification';

const sent: Notification = {
  id: 'n-1',
  event: 'order.filled',
  message: 'BUY 0.01 BTC/USDT @ 97,250.00',
  status: 'SENT',
  created_at: '2026-12-01T10:00:00Z',
};

const failed: Notification = {
  id: 'n-2',
  event: 'strategy.signal',
  message: 'SELL signal generated',
  status: 'FAILED',
  created_at: '2026-12-02T10:00:00Z',
};

const settings: NotificationSettings = {
  events: ['order.filled', 'order.rejected'],
  telegram_chat_id: '-1001234567890',
  muted: false,
};

const routes = {
  'GET /api/notification/notifications': { body: [sent, failed] },
  'GET /api/notification/settings': { body: settings },
};

describe('NotificationsPage', () => {
  it('shows the feed newest first with event labels and statuses', async () => {
    mockApi(routes);
    renderWithProviders(<NotificationsPage />);

    const table = await screen.findByRole('table', { name: 'Notification history' });
    const rows = within(table).getAllByRole('row');
    expect(rows).toHaveLength(3);
    expect(rows[1]).toHaveTextContent('Strategy signal');
    expect(rows[1]).toHaveTextContent('FAILED');
    expect(rows[2]).toHaveTextContent('Order filled');
    expect(rows[2]).toHaveTextContent('SENT');
    expect(rows[2]).toHaveTextContent('BTC/USDT');
  });

  it('saves the selected events, chat ID and mute flag with PUT', async () => {
    const fetchMock = mockApi({
      ...routes,
      'PUT /api/notification/settings': (init) => ({ body: JSON.parse(String(init?.body)) }),
    });
    renderWithProviders(<NotificationsPage />);

    await screen.findByRole('table', { name: 'Notification history' });

    await userEvent.click(screen.getByLabelText('Order rejected'));
    await userEvent.click(screen.getByLabelText('Strategy signal'));
    const chatId = screen.getByLabelText('Telegram chat ID');
    await userEvent.clear(chatId);
    await userEvent.type(chatId, '@team_alerts');
    await userEvent.click(screen.getByLabelText('Mute notifications'));
    await userEvent.click(screen.getByRole('button', { name: 'Save settings' }));

    expect(await screen.findByText('Settings saved.')).toBeInTheDocument();
    const put = fetchMock.mock.calls.find(([, init]) => init?.method === 'PUT');
    expect(JSON.parse(String(put?.[1]?.body))).toEqual({
      events: ['order.filled', 'strategy.signal'],
      telegram_chat_id: '@team_alerts',
      muted: true,
    });
  });

  it('validates the chat ID before saving', async () => {
    const fetchMock = mockApi(routes);
    renderWithProviders(<NotificationsPage />);

    const chatId = await screen.findByLabelText('Telegram chat ID');
    await userEvent.clear(chatId);
    await userEvent.type(chatId, 'not a chat id');
    await userEvent.click(screen.getByRole('button', { name: 'Save settings' }));

    expect(
      await screen.findByText('Enter a chat ID such as -1001234567890 or @my_channel.'),
    ).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalledWith(
      '/api/notification/settings',
      expect.objectContaining({ method: 'PUT' }),
    );
  });

  it('sends a test message and refreshes the feed', async () => {
    const fetchMock = mockApi({
      ...routes,
      'POST /api/notification/notifications/test': { body: sent },
    });
    renderWithProviders(<NotificationsPage />);

    await userEvent.click(await screen.findByRole('button', { name: 'Send test message' }));

    expect(await screen.findByText('Test message sent.')).toBeInTheDocument();
    const posts = fetchMock.mock.calls.filter(
      ([url, init]) => url === '/api/notification/notifications/test' && init?.method === 'POST',
    );
    expect(posts).toHaveLength(1);
    await waitFor(() => {
      const gets = fetchMock.mock.calls.filter(
        ([url]) => url === '/api/notification/notifications',
      );
      expect(gets.length).toBeGreaterThanOrEqual(2);
    });
  });

  it('shows server errors from save and send', async () => {
    mockApi({
      ...routes,
      'PUT /api/notification/settings': { status: 422, body: { detail: 'invalid chat id' } },
      'POST /api/notification/notifications/test': {
        status: 503,
        body: { detail: 'Telegram unreachable' },
      },
    });
    renderWithProviders(<NotificationsPage />);

    await userEvent.click(await screen.findByRole('button', { name: 'Save settings' }));
    expect(await screen.findByText('Could not save: invalid chat id')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Send test message' }));
    expect(await screen.findByText('Could not send: Telegram unreachable')).toBeInTheDocument();
  });

  it('shows empty and error states', async () => {
    mockApi({
      'GET /api/notification/notifications': { body: [] },
      'GET /api/notification/settings': {
        status: 503,
        body: { detail: 'Notification settings unavailable' },
      },
    });
    renderWithProviders(<NotificationsPage />);

    expect(await screen.findByText('No notifications yet.')).toBeInTheDocument();
    expect(await screen.findByRole('alert')).toHaveTextContent('Notification settings unavailable');
  });
});
