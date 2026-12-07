-- Threads Poster live dashboard schema. Run in Supabase SQL Editor.
create table if not exists public.live_events (
  id bigint generated always as identity primary key,
  created_at timestamptz not null default now(),
  run_id text not null,
  stage text not null,
  level text not null default 'info',
  message text not null,
  source text not null default 'github-actions'
);
create index if not exists live_events_created_at_idx on public.live_events (created_at desc);
create index if not exists live_events_run_id_idx on public.live_events (run_id);
alter table public.live_events enable row level security;
drop policy if exists "Public can read live dashboard events" on public.live_events;
create policy "Public can read live dashboard events" on public.live_events for select to anon using (true);
grant select on public.live_events to anon;
grant select, insert on public.live_events to service_role;
do $$ begin alter publication supabase_realtime add table public.live_events; exception when duplicate_object then null; end $$;

create table if not exists public.live_snapshots (
  id integer primary key,
  updated_at timestamptz not null default now(),
  data jsonb not null default '{}'::jsonb
);
alter table public.live_snapshots enable row level security;
drop policy if exists "Public can read Threads Poster snapshot" on public.live_snapshots;
create policy "Public can read Threads Poster snapshot" on public.live_snapshots for select to anon using (true);
grant select on public.live_snapshots to anon;
grant select, insert, update on public.live_snapshots to service_role;
do $$ begin alter publication supabase_realtime add table public.live_snapshots; exception when duplicate_object then null; end $$;
