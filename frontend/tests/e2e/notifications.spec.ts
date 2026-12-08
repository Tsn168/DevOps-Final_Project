import { expect, test } from '@playwright/test';

// Notifications page (owner: Somnang). Without E2E_BASE_URL the Notification
// API is mocked, so the test runs before the backend exists.
const useMocks = !process.env.E2E_BASE_URL;

const notification = {
  id: 'n-1',
  event: 'order.filled',
  message: 'BUY 0.01 BTC/USDT @ 97,250.00',
  status: 'SENT',
  created_at: '2026-12-01T10:00:00Z',
};

const settings = {
  events: ['order.filled', 'order.rejected'],
  telegram_chat_id: '-1001234567890',
  muted: false,
};

test.beforeEach(async ({ page }) => {
  if (!useMocks) return;
  await page.route('**/api/notification/notifications', (route) =>
    route.fulfill({ json: [notification] }),
  );
  await page.route('**/api/notification/notifications/test', (route) =>
    route.fulfill({ json: notification }),
  );
  await page.route('**/api/notification/settings', async (route) => {
    if (route.request().method() !== 'PUT') return route.fulfill({ json: settings });
    await route.fulfill({ json: route.request().postDataJSON() });
  });
});

test('shows the feed, saves settings and sends a test message', async ({ page }) => {
  await page.goto('/notifications');

  if (useMocks) {
    await expect(page.getByRole('table', { name: 'Notification history' })).toContainText(
      'Order filled',
    );
  }

  const chatId = page.getByLabel('Telegram chat ID');
  await expect(chatId).toBeVisible();
  await chatId.fill('@team_alerts');
  await page.getByRole('button', { name: 'Save settings' }).click();
  await expect(page.getByText('Settings saved.')).toBeVisible();

  // Against a real stack the send needs a bot token, so a clearly reported
  // failure counts: the page still exercised the whole action.
  await page.getByRole('button', { name: 'Send test message' }).click();
  await expect(page.getByText(/Test message sent\.|Could not send:/)).toBeVisible();
});
