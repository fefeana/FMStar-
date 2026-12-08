-- FMStar initial cloud schema.
-- Apply only to a verified Supabase project after reviewing its existing objects.
-- All user-owned rows are scoped to Supabase Auth via auth.uid().
begin;

create table public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  display_name text,
  avatar_url text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table public.projects (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  name text not null check (length(trim(name)) between 1 and 160),
  description text,
  settings jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (id, owner_id)
);

create table public.creations (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  project_id uuid,
  title text not null check (length(trim(title)) between 1 and 240),
  content text not null default '',
  type text not null check (type in ('poetry', 'song', 'video', 'audio', 'image', 'other')),
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  foreign key (project_id, owner_id) references public.projects(id, owner_id) on delete set null (project_id)
);

create table public.assets (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  project_id uuid,
  kind text not null check (kind in ('prompt', 'image', 'audio', 'video', 'export', 'other')),
  bucket_name text,
  object_path text,
  title text,
  mime_type text,
  size_bytes bigint check (size_bytes is null or size_bytes >= 0),
  metadata jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  foreign key (project_id, owner_id) references public.projects(id, owner_id) on delete set null,
  check ((bucket_name is null) = (object_path is null))
);

create table public.generation_jobs (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  project_id uuid,
  job_type text not null check (length(trim(job_type)) between 1 and 80),
  status text not null default 'queued'
    check (status in ('queued', 'running', 'succeeded', 'failed', 'cancelled')),
  prompt text,
  provider text,
  model text,
  input jsonb not null default '{}'::jsonb,
  output jsonb,
  error_code text,
  error_message text,
  progress smallint not null default 0 check (progress between 0 and 100),
  started_at timestamptz,
  completed_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (id, owner_id),
  foreign key (project_id, owner_id) references public.projects(id, owner_id) on delete set null (project_id)
);

create table public.job_events (
  id bigint generated always as identity primary key,
  job_id uuid not null,
  owner_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  event_type text not null check (length(trim(event_type)) between 1 and 80),
  payload jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  foreign key (job_id, owner_id) references public.generation_jobs(id, owner_id) on delete cascade
);

create table public.library_items (
  id uuid primary key default gen_random_uuid(),
  category text not null,
  title text not null,
  description text,
  source_url text,
  license_name text,
  attribution text,
  permitted_uses text[] not null default '{}',
  metadata jsonb not null default '{}'::jsonb,
  is_published boolean not null default false,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table public.provider_connections (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  provider text not null,
  display_name text,
  secret_reference text,
  config jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (id, owner_id)
);

create index projects_owner_created_idx on public.projects(owner_id, created_at desc);
create index creations_owner_created_idx on public.creations(owner_id, created_at desc);
create index creations_owner_type_created_idx on public.creations(owner_id, type, created_at desc);
create index assets_owner_created_idx on public.assets(owner_id, created_at desc);
create index generation_jobs_owner_created_idx on public.generation_jobs(owner_id, created_at desc);
create index generation_jobs_status_created_idx on public.generation_jobs(status, created_at);
create index job_events_job_created_idx on public.job_events(job_id, created_at);
create index library_items_published_category_idx on public.library_items(category) where is_published;

create or replace function public.set_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

create trigger profiles_set_updated_at before update on public.profiles
for each row execute function public.set_updated_at();
create trigger projects_set_updated_at before update on public.projects
for each row execute function public.set_updated_at();
create trigger creations_set_updated_at before update on public.creations
for each row execute function public.set_updated_at();
create trigger assets_set_updated_at before update on public.assets
for each row execute function public.set_updated_at();
create trigger generation_jobs_set_updated_at before update on public.generation_jobs
for each row execute function public.set_updated_at();
create trigger library_items_set_updated_at before update on public.library_items
for each row execute function public.set_updated_at();
create trigger provider_connections_set_updated_at before update on public.provider_connections
for each row execute function public.set_updated_at();

create or replace function public.handle_new_auth_user()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
  insert into public.profiles (id, display_name, avatar_url)
  values (
    new.id,
    nullif(new.raw_user_meta_data ->> 'full_name', ''),
    nullif(new.raw_user_meta_data ->> 'avatar_url', '')
  )
  on conflict (id) do nothing;
  return new;
end;
$$;

create trigger on_auth_user_created
after insert on auth.users
for each row execute function public.handle_new_auth_user();

alter table public.profiles enable row level security;
alter table public.projects enable row level security;
alter table public.creations enable row level security;
alter table public.assets enable row level security;
alter table public.generation_jobs enable row level security;
alter table public.job_events enable row level security;
alter table public.library_items enable row level security;
alter table public.provider_connections enable row level security;

create policy "profiles_select_own" on public.profiles
for select to authenticated using ((select auth.uid()) = id);
create policy "profiles_insert_own" on public.profiles
for insert to authenticated with check ((select auth.uid()) = id);
create policy "profiles_update_own" on public.profiles
for update to authenticated using ((select auth.uid()) = id)
with check ((select auth.uid()) = id);

create policy "projects_select_own" on public.projects
for select to authenticated using ((select auth.uid()) = owner_id);
create policy "projects_insert_own" on public.projects
for insert to authenticated with check ((select auth.uid()) = owner_id);
create policy "projects_update_own" on public.projects
for update to authenticated using ((select auth.uid()) = owner_id)
with check ((select auth.uid()) = owner_id);
create policy "projects_delete_own" on public.projects
for delete to authenticated using ((select auth.uid()) = owner_id);

create policy "creations_select_own" on public.creations
for select to authenticated using ((select auth.uid()) = owner_id);
create policy "creations_insert_own" on public.creations
for insert to authenticated with check ((select auth.uid()) = owner_id);
create policy "creations_update_own" on public.creations
for update to authenticated using ((select auth.uid()) = owner_id)
with check ((select auth.uid()) = owner_id);
create policy "creations_delete_own" on public.creations
for delete to authenticated using ((select auth.uid()) = owner_id);

create policy "assets_select_own" on public.assets
for select to authenticated using ((select auth.uid()) = owner_id);
create policy "assets_insert_own" on public.assets
for insert to authenticated with check ((select auth.uid()) = owner_id);
create policy "assets_update_own" on public.assets
for update to authenticated using ((select auth.uid()) = owner_id)
with check ((select auth.uid()) = owner_id);
create policy "assets_delete_own" on public.assets
for delete to authenticated using ((select auth.uid()) = owner_id);

create policy "generation_jobs_select_own" on public.generation_jobs
for select to authenticated using ((select auth.uid()) = owner_id);
create policy "generation_jobs_insert_own" on public.generation_jobs
for insert to authenticated with check ((select auth.uid()) = owner_id);
create policy "generation_jobs_update_own" on public.generation_jobs
for update to authenticated using ((select auth.uid()) = owner_id)
with check ((select auth.uid()) = owner_id);
create policy "generation_jobs_delete_own" on public.generation_jobs
for delete to authenticated using ((select auth.uid()) = owner_id);

create policy "job_events_select_own" on public.job_events
for select to authenticated using ((select auth.uid()) = owner_id);
create policy "job_events_insert_own" on public.job_events
for insert to authenticated with check (
  (select auth.uid()) = owner_id
  and exists (
    select 1 from public.generation_jobs j
    where j.id = job_id and j.owner_id = (select auth.uid())
  )
);

create policy "library_items_read_published" on public.library_items
for select to authenticated using (is_published);

-- provider_connections intentionally has no authenticated/anon policies.

grant usage on schema public to authenticated;
grant select, insert, update on public.profiles to authenticated;
grant select, insert, update, delete on public.projects to authenticated;
grant select, insert, update, delete on public.creations to authenticated;
grant select, insert, update, delete on public.assets to authenticated;
grant select, insert, update, delete on public.generation_jobs to authenticated;
grant select, insert on public.job_events to authenticated;
grant select on public.library_items to authenticated;
revoke all on public.profiles, public.projects, public.creations, public.assets,
  public.generation_jobs, public.job_events, public.library_items,
  public.provider_connections from anon;
revoke all on public.provider_connections from authenticated;

grant all on public.profiles, public.projects, public.creations, public.assets,
  public.generation_jobs, public.job_events, public.library_items,
  public.provider_connections to service_role;
grant usage, select on all sequences in schema public to service_role;

commit;
