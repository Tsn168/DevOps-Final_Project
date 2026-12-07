// Owner: Somnang (README B5).
import { PageHeader } from '@/components';
import { NotificationFeed } from './NotificationFeed';
import { TelegramSettingsForm } from './TelegramSettingsForm';

export function NotificationsPage() {
  return (
    <>
      <PageHeader
        title="Notifications"
        description="What the bot has told the team, and where it sends it."
      />
      <div className="grid gap-6 xl:grid-cols-[1fr_20rem]">
        <NotificationFeed />
        <TelegramSettingsForm />
      </div>
    </>
  );
}
