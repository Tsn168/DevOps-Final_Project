import { useQuery } from '@tanstack/react-query';
import { notificationApi } from '@/app/api';
import type { Notification } from '@/app/api/notification';
import { DataTable, QueryState, formatDateTime, type Column } from '@/components';
import { eventLabel } from './notificationSettings';

const columns: Column<Notification>[] = [
  { key: 'time', header: 'Time', render: (n) => formatDateTime(n.created_at) },
  { key: 'event', header: 'Event', render: (n) => eventLabel(n.event) },
  {
    key: 'message',
    header: 'Message',
    render: (n) => (
      <span title={n.message} className="block max-w-md whitespace-normal">
        {n.message}
      </span>
    ),
  },
  {
    key: 'status',
    header: 'Status',
    render: (n) => (
      <span
        className={`rounded px-2 py-0.5 text-xs font-medium ${
          n.status === 'SENT' ? 'bg-emerald-50 text-emerald-700' : 'bg-red-50 text-red-700'
        }`}
      >
        {n.status}
      </span>
    ),
  },
];

export function NotificationFeed() {
  const notifications = useQuery({
    queryKey: ['notification', 'notifications'],
    queryFn: notificationApi.listNotifications,
  });

  return (
    <section aria-labelledby="notification-feed-title">
      <h2 id="notification-feed-title" className="mb-3 text-sm font-semibold text-slate-700">
        Notification history
      </h2>
      <QueryState
        query={notifications}
        isEmpty={(d) => d.length === 0}
        emptyMessage="No notifications yet."
      >
        {(data) => (
          <DataTable
            caption="Notification history"
            columns={columns}
            rows={[...data].sort((a, b) => b.created_at.localeCompare(a.created_at))}
            rowKey={(n) => n.id}
          />
        )}
      </QueryState>
    </section>
  );
}
