-- pgTAP schema and RLS contract tests; run with: supabase test db
begin;
select plan(19);

select has_table('public', 'profiles', 'profiles table exists');
select has_table('public', 'projects', 'projects table exists');
select has_table('public', 'creations', 'dashboard creations table exists');
select has_table('public', 'assets', 'assets table exists');
select has_table('public', 'generation_jobs', 'generation_jobs table exists');
select has_table('public', 'job_events', 'job_events table exists');
select has_table('public', 'library_items', 'library_items table exists');
select has_table('public', 'provider_connections', 'provider_connections table exists');

select ok((select relrowsecurity from pg_class where oid = 'public.profiles'::regclass), 'profiles RLS enabled');
select ok((select relrowsecurity from pg_class where oid = 'public.projects'::regclass), 'projects RLS enabled');
select ok((select relrowsecurity from pg_class where oid = 'public.creations'::regclass), 'creations RLS enabled');
select ok((select relrowsecurity from pg_class where oid = 'public.assets'::regclass), 'assets RLS enabled');
select ok((select relrowsecurity from pg_class where oid = 'public.generation_jobs'::regclass), 'generation_jobs RLS enabled');
select ok((select relrowsecurity from pg_class where oid = 'public.job_events'::regclass), 'job_events RLS enabled');
select ok((select relrowsecurity from pg_class where oid = 'public.library_items'::regclass), 'library_items RLS enabled');
select ok((select relrowsecurity from pg_class where oid = 'public.provider_connections'::regclass), 'provider_connections RLS enabled');

select ok(not exists (
  select 1 from pg_policies
  where schemaname = 'public' and tablename = 'provider_connections'
), 'provider_connections has no browser-facing RLS policy');
select ok(not has_table_privilege('authenticated', 'public.provider_connections', 'select'),
  'authenticated role cannot select provider connection metadata');
select ok(not has_table_privilege('anon', 'public.creations', 'select'),
  'anonymous role cannot select private creations');

select * from finish();
rollback;
