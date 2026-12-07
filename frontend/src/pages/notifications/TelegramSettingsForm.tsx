import { useState, type ChangeEvent, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { notificationApi } from '@/app/api';
import type { NotificationSettings } from '@/app/api/notification';
import { Button, CheckboxField, QueryState, TextField } from '@/components';
import {
  NOTIFIABLE_EVENTS,
  toInput,
  toSettings,
  validateSettings,
  type SettingsErrors,
  type SettingsInput,
} from './notificationSettings';

export function TelegramSettingsForm() {
  const settings = useQuery({
    queryKey: ['notification', 'settings'],
    queryFn: notificationApi.getSettings,
    refetchInterval: false, // don't overwrite the form while the user edits it
  });

  return (
    <section
      aria-labelledby="telegram-settings-title"
      className="rounded-lg border border-slate-200 bg-white p-4"
    >
      <h2 id="telegram-settings-title" className="mb-3 text-sm font-semibold text-slate-700">
        Telegram settings
      </h2>
      <QueryState query={settings}>{(data) => <SettingsEditor initial={data} />}</QueryState>
    </section>
  );
}

function SettingsEditor({ initial }: { initial: NotificationSettings }) {
  const queryClient = useQueryClient();
  const [values, setValues] = useState<SettingsInput>(() => toInput(initial));
  const [errors, setErrors] = useState<SettingsErrors>({});

  const save = useMutation({
    mutationFn: (input: SettingsInput) => notificationApi.updateSettings(toSettings(input)),
    onSuccess: (saved) => queryClient.setQueryData(['notification', 'settings'], saved),
  });

  const test = useMutation({
    mutationFn: () => notificationApi.sendTest(),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['notification', 'notifications'] }),
  });

  const toggleEvent = (event: string, checked: boolean) => {
    setValues((v) => ({
      ...v,
      events: checked ? [...v.events, event] : v.events.filter((e) => e !== event),
    }));
    save.reset();
  };

  const setChatId = (e: ChangeEvent<HTMLInputElement>) => {
    setValues((v) => ({ ...v, telegram_chat_id: e.target.value }));
    save.reset();
    test.reset();
  };

  const setMuted = (e: ChangeEvent<HTMLInputElement>) => {
    setValues((v) => ({ ...v, muted: e.target.checked }));
    save.reset();
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    const found = validateSettings(values);
    setErrors(found);
    if (Object.keys(found).length === 0) save.mutate(values);
  };

  return (
    <form onSubmit={onSubmit} noValidate className="space-y-4">
      <fieldset>
        <legend className="text-sm font-medium text-slate-700">Notify me about</legend>
        <div className="mt-2 space-y-2">
          {NOTIFIABLE_EVENTS.map((event) => (
            <CheckboxField
              key={event.value}
              label={event.label}
              checked={values.events.includes(event.value)}
              onChange={(e) => toggleEvent(event.value, e.target.checked)}
            />
          ))}
        </div>
      </fieldset>
      <TextField
        label="Telegram chat ID"
        value={values.telegram_chat_id}
        onChange={setChatId}
        error={errors.telegram_chat_id}
        hint="Numeric ID or @channel"
      />
      <CheckboxField
        label="Mute notifications"
        hint="Subscribed events are not sent while muted."
        checked={values.muted}
        onChange={setMuted}
      />
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={save.isPending}>
          {save.isPending ? 'Saving…' : 'Save settings'}
        </Button>
        <Button variant="secondary" onClick={() => test.mutate()} disabled={test.isPending}>
          {test.isPending ? 'Sending…' : 'Send test message'}
        </Button>
      </div>
      {save.isSuccess && (
        <p role="status" className="text-sm text-emerald-600">
          Settings saved.
        </p>
      )}
      {save.isError && (
        <p role="alert" className="text-sm text-red-600">
          Could not save: {save.error.message}
        </p>
      )}
      {test.isSuccess && (
        <p role="status" className="text-sm text-emerald-600">
          Test message sent.
        </p>
      )}
      {test.isError && (
        <p role="alert" className="text-sm text-red-600">
          Could not send: {test.error.message}
        </p>
      )}
    </form>
  );
}
