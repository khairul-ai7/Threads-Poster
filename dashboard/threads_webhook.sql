-- Threads webhook inbox. Run once in Supabase SQL Editor.
create table if not exists public.threads_webhook_events (
  id bigint generated always as identity primary key,
  event_key text not null unique,
  topic text not null default 'unknown',
  target_id text,
  payload jsonb not null,
  received_at timestamptz not null default now(),
  status text not null default 'received',
  processed_at timestamptz,
  processing_error text
);

create index if not exists threads_webhook_events_received_at_idx
  on public.threads_webhook_events (received_at desc);
create index if not exists threads_webhook_events_status_idx
  on public.threads_webhook_events (status, received_at);

alter table public.threads_webhook_events enable row level security;
revoke all on public.threads_webhook_events from anon, authenticated;
grant select, insert, update, delete on public.threads_webhook_events to service_role;
