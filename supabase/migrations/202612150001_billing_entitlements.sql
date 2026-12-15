-- FMStar AI Studio billing and entitlement foundation.
-- Additive migration: does not drop or rewrite existing user data.
-- Apply only after linking the intended NEW/active Supabase project and reviewing its schema.
-- Payments are one-time by default; this schema does not implement automatic renewals.
begin;

create table if not exists public.subscription_plans (
  id uuid primary key default gen_random_uuid(),
  code text not null unique check (length(trim(code)) between 2 and 64),
  name text not null check (length(trim(name)) between 2 and 120),
  billing_period text not null check (billing_period in ('weekly', 'monthly', 'yearly')),
  price numeric(12,2) not null check (price >= 0),
  currency char(3) not null default 'USD',
  features jsonb not null default '{}'::jsonb,
  is_active boolean not null default true,
  sort_order integer not null default 0,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.user_subscriptions (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references public.profiles(id) on delete cascade,
  plan_id uuid not null references public.subscription_plans(id) on delete restrict,
  status text not null default 'pending'
    check (status in ('pending', 'active', 'expired', 'cancelled', 'refunded')),
  starts_at timestamptz,
  ends_at timestamptz,
  cancelled_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (id, owner_id),
  check (ends_at is null or starts_at is null or ends_at > starts_at)
);

create table if not exists public.payment_transactions (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references public.profiles(id) on delete cascade,
  subscription_id uuid references public.user_subscriptions(id) on delete set null,
  provider text not null check (length(trim(provider)) between 2 and 40),
  payment_method text not null check (length(trim(payment_method)) between 2 and 40),
  provider_reference text,
  idempotency_key text unique,
  amount numeric(12,2) not null check (amount >= 0),
  currency char(3) not null default 'USD',
  status text not null default 'pending'
    check (status in ('pending', 'succeeded', 'failed', 'refunded')),
  receipt_url text,
  failure_code text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (provider, provider_reference)
);

create table if not exists public.user_entitlements (
  id uuid primary key default gen_random_uuid(),
  owner_id uuid not null references public.profiles(id) on delete cascade,
  entitlement_key text not null check (length(trim(entitlement_key)) between 2 and 100),
  entitlement_value jsonb not null default 'true'::jsonb,
  source_subscription_id uuid references public.user_subscriptions(id) on delete set null,
  valid_until timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (owner_id, entitlement_key)
);

create index if not exists user_subscriptions_owner_status_idx
  on public.user_subscriptions(owner_id, status, ends_at desc);
create index if not exists payment_transactions_owner_created_idx
  on public.payment_transactions(owner_id, created_at desc);
create index if not exists user_entitlements_owner_valid_idx
  on public.user_entitlements(owner_id, valid_until);

create or replace function public.fmstar_set_updated_at()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

drop trigger if exists subscription_plans_set_updated_at on public.subscription_plans;
create trigger subscription_plans_set_updated_at before update on public.subscription_plans
for each row execute function public.fmstar_set_updated_at();
drop trigger if exists user_subscriptions_set_updated_at on public.user_subscriptions;
create trigger user_subscriptions_set_updated_at before update on public.user_subscriptions
for each row execute function public.fmstar_set_updated_at();
drop trigger if exists payment_transactions_set_updated_at on public.payment_transactions;
create trigger payment_transactions_set_updated_at before update on public.payment_transactions
for each row execute function public.fmstar_set_updated_at();
drop trigger if exists user_entitlements_set_updated_at on public.user_entitlements;
create trigger user_entitlements_set_updated_at before update on public.user_entitlements
for each row execute function public.fmstar_set_updated_at();

alter table public.subscription_plans enable row level security;
alter table public.user_subscriptions enable row level security;
alter table public.payment_transactions enable row level security;
alter table public.user_entitlements enable row level security;

drop policy if exists subscription_plans_read_active on public.subscription_plans;
create policy subscription_plans_read_active on public.subscription_plans
for select to authenticated using (is_active);

drop policy if exists user_subscriptions_read_own on public.user_subscriptions;
create policy user_subscriptions_read_own on public.user_subscriptions
for select to authenticated using ((select auth.uid()) = owner_id);

drop policy if exists payment_transactions_read_own on public.payment_transactions;
create policy payment_transactions_read_own on public.payment_transactions
for select to authenticated using ((select auth.uid()) = owner_id);

drop policy if exists user_entitlements_read_own on public.user_entitlements;
create policy user_entitlements_read_own on public.user_entitlements
for select to authenticated using ((select auth.uid()) = owner_id);

grant select on public.subscription_plans to authenticated;
grant select on public.user_subscriptions to authenticated;
grant select on public.payment_transactions to authenticated;
grant select on public.user_entitlements to authenticated;

revoke all on public.subscription_plans, public.user_subscriptions,
  public.payment_transactions, public.user_entitlements from anon;
revoke insert, update, delete on public.subscription_plans, public.user_subscriptions,
  public.payment_transactions, public.user_entitlements from authenticated;

grant all on public.subscription_plans, public.user_subscriptions,
  public.payment_transactions, public.user_entitlements to service_role;

commit;
