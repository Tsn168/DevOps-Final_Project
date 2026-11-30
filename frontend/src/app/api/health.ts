import { get } from './http';

/** Services shown in the status bar, keyed by their gateway prefix (/api/<key>). */
export const SERVICES = [
  { key: 'market', label: 'Market Data' },
  { key: 'strategy', label: 'Strategy' },
  { key: 'trading', label: 'Trading' },
  { key: 'portfolio', label: 'Portfolio' },
  { key: 'notification', label: 'Notification' },
] as const;

export type ServiceKey = (typeof SERVICES)[number]['key'];

export const healthApi = {
  check: (service: ServiceKey) => get<{ status: string }>(`/${service}/health`),
};
