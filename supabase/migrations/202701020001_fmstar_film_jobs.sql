-- FMStar multi-scene film jobs. Apply manually after reviewing in the Supabase SQL editor.
create table if not exists public.fmstar_film_jobs (
  id uuid primary key,
  owner_id uuid not null references auth.users(id) on delete cascade,
  plan_id text not null,
  status text not null default 'queued'
    check (status in ('queued', 'processing', 'completed', 'failed')),
  stage text not null default 'queued',
  progress integer not null default 0 check (progress between 0 and 100),
  title text not null default 'FMStar Film',
  plan jsonb not null,
  scenes jsonb not null default '[]'::jsonb,
  music jsonb,
  cost jsonb,
  artifact jsonb,
  error_message text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create unique index if not exists fmstar_film_jobs_owner_plan_active_idx
  on public.fmstar_film_jobs (owner_id, plan_id)
  where status <> 'failed';

create index if not exists fmstar_film_jobs_owner_created_idx
  on public.fmstar_film_jobs (owner_id, created_at desc);
create index if not exists fmstar_film_jobs_queue_idx
  on public.fmstar_film_jobs (status, created_at)
  where status = 'queued';

alter table public.fmstar_film_jobs enable row level security;

drop policy if exists "Users can read their own FMStar film jobs"
  on public.fmstar_film_jobs;
create policy "Users can read their own FMStar film jobs"
  on public.fmstar_film_jobs
  for select to authenticated
  using (auth.uid() = owner_id);

grant select on public.fmstar_film_jobs to authenticated;
grant all on public.fmstar_film_jobs to service_role;

-- Create the private bucket only if it does not already exist.
-- Existing bucket visibility is deliberately not changed by this migration.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('fmstar-videos', 'fmstar-videos', false, 52428800, array['video/mp4'])
on conflict (id) do nothing;
