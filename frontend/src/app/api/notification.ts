// Notification Service client (owner: Somnang). Types follow README §3.6;
// refine them once the OpenAPI contract is agreed.
import { get, post, put } from './http';

export interface Notification {
  id: string;
  event: string;
  message: string;
  status: 'SENT' | 'FAILED';
  created_at: string;
}

export interface NotificationSettings {
  events: string[];
  telegram_chat_id: string;
  muted: boolean;
}

export const notificationApi = {
  listNotifications: () => get<Notification[]>('/notification/notifications'),
  getSettings: () => get<NotificationSettings>('/notification/settings'),
  updateSettings: (body: NotificationSettings) =>
    put<NotificationSettings>('/notification/settings', body),
  sendTest: () => post<Notification>('/notification/notifications/test'),
};
