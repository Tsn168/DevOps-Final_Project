import type { NotificationSettings } from '@/app/api/notification';

/** Events the team can subscribe to (README §3.6 and docs/events). */
export const NOTIFIABLE_EVENTS = [
  { value: 'order.filled', label: 'Order filled' },
  { value: 'order.rejected', label: 'Order rejected' },
  { value: 'strategy.signal', label: 'Strategy signal' },
] as const;

const EVENT_LABELS: Record<string, string> = {
  ...Object.fromEntries(NOTIFIABLE_EVENTS.map((e) => [e.value, e.label] as const)),
  pipeline: 'Pipeline result',
  test: 'Test message',
  'daily.summary': 'Daily summary',
};

export function eventLabel(event: string): string {
  return EVENT_LABELS[event] ?? event;
}

export interface SettingsInput {
  events: string[];
  telegram_chat_id: string;
  muted: boolean;
}

export type SettingsErrors = Partial<Record<'telegram_chat_id', string>>;

// Telegram chat IDs are numeric (groups start with -100) or a public @channel.
const CHAT_ID_PATTERN = /^(-?\d+|@[A-Za-z0-9_]{3,})$/;

export function toInput(settings: NotificationSettings): SettingsInput {
  return {
    events: [...settings.events],
    telegram_chat_id: settings.telegram_chat_id,
    muted: settings.muted,
  };
}

export function validateSettings(input: SettingsInput): SettingsErrors {
  const errors: SettingsErrors = {};
  if (!CHAT_ID_PATTERN.test(input.telegram_chat_id.trim())) {
    errors.telegram_chat_id = 'Enter a chat ID such as -1001234567890 or @my_channel.';
  }
  return errors;
}

export function toSettings(input: SettingsInput): NotificationSettings {
  return {
    events: input.events,
    telegram_chat_id: input.telegram_chat_id.trim(),
    muted: input.muted,
  };
}
