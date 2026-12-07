import { describe, expect, it } from 'vitest';
import type { NotificationSettings } from '@/app/api/notification';
import {
  eventLabel,
  NOTIFIABLE_EVENTS,
  toInput,
  toSettings,
  validateSettings,
} from './notificationSettings';

describe('validateSettings', () => {
  it('accepts numeric and @channel chat IDs', () => {
    expect(validateSettings({ events: [], telegram_chat_id: '-1001234567890', muted: false }))
      .toEqual({});
    expect(validateSettings({ events: [], telegram_chat_id: ' 12345 ', muted: true })).toEqual(
      {},
    );

    
    expect(validateSettings({ events: [], telegram_chat_id: '@team_alerts', muted: false }))
      .toEqual({});
  });

  it.each(['', 'my channel', 'abc', '@ab'])('rejects chat ID %j', (chatId) => {
    expect(validateSettings({ events: [], telegram_chat_id: chatId, muted: false })).toHaveProperty(
      'telegram_chat_id',
    );
  });
});

describe('toInput / toSettings', () => {
  const settings: NotificationSettings = {
    events: ['order.filled', 'order.rejected'],
    telegram_chat_id: ' -100123 ',
    muted: false,
  };

  it('copies the event list instead of sharing it', () => {
    const input = toInput(settings);
    input.events.push('strategy.signal');
    expect(settings.events).toEqual(['order.filled', 'order.rejected']);
  });

  it('trims the chat ID when saving', () => {
    expect(toSettings(toInput(settings))).toEqual({
      events: ['order.filled', 'order.rejected'],
      telegram_chat_id: '-100123',
      muted: false,
    });
  });
});

describe('eventLabel', () => {
  it('maps known events, pipeline, and falls back to the raw name', () => {
    expect(eventLabel('order.filled')).toBe('Order filled');
    expect(eventLabel('pipeline')).toBe('Pipeline result');
    expect(eventLabel('something.else')).toBe('something.else');
    expect(NOTIFIABLE_EVENTS.map((e) => e.value)).toEqual([
      'order.filled',
      'order.rejected',
      'strategy.signal',
    ]);
  });
});
