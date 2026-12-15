from pathlib import Path
import re

root = Path(__file__).resolve().parents[1]
initial = (root / "supabase/migrations/202612090001_initial_fmstar_schema.sql").read_text(encoding="utf-8")
billing = (root / "supabase/migrations/202612150001_billing_entitlements.sql").read_text(encoding="utf-8")

initial_tables = (
    "profiles", "projects", "creations", "assets",
    "generation_jobs", "job_events", "library_items", "provider_connections",
)
for table in initial_tables:
    if not re.search(rf"create table public\.{table}\s*\(", initial, re.I):
        raise SystemExit(f"Missing initial Supabase table: {table}")
    if not re.search(rf"alter table public\.{table} enable row level security", initial, re.I):
        raise SystemExit(f"RLS is not enabled for initial table: {table}")

if initial.count("default auth.uid()") != 6:
    raise SystemExit("Expected auth.uid() ownership defaults on all six initial owner-scoped tables")

for table in ("projects", "creations", "assets", "generation_jobs"):
    if not re.search(rf"create policy .* on public\.{table}\s+for select to authenticated using \(\(select auth\.uid\(\)\) = owner_id\)", initial, re.I | re.S):
        raise SystemExit(f"Missing owner-scoped SELECT policy for: {table}")

if re.search(r"create policy .* on public\.provider_connections", initial, re.I):
    raise SystemExit("provider_connections must not have a browser-facing policy")

billing_tables = (
    "subscription_plans", "user_subscriptions",
    "payment_transactions", "user_entitlements",
)
for table in billing_tables:
    if not re.search(rf"create table if not exists public\.{table}\s*\(", billing, re.I):
        raise SystemExit(f"Missing billing table: {table}")
    if not re.search(rf"alter table public\.{table} enable row level security", billing, re.I):
        raise SystemExit(f"RLS is not enabled for billing table: {table}")

for table in ("user_subscriptions", "payment_transactions", "user_entitlements"):
    if not re.search(rf"create policy .* on public\.{table}\s+for select to authenticated using \(\(select auth\.uid\(\)\) = owner_id\)", billing, re.I | re.S):
        raise SystemExit(f"Missing owner-scoped billing SELECT policy for: {table}")

if re.search(r"create policy .* on public\.(payment_transactions|user_subscriptions|user_entitlements)\s+for (insert|update|delete)", billing, re.I):
    raise SystemExit("Billing writes must remain server-only")
if re.search(r"auto_renew\s+boolean\s+not null\s+default\s+true", billing, re.I):
    raise SystemExit("Automatic renewals must not be enabled by default")
if re.search(r"(card_number|cvv|cvc|security_code)\s+", billing, re.I):
    raise SystemExit("Do not store payment card numbers or security codes")

for source_file in (root / "frontend/src").rglob("*"):
    if source_file.is_file() and "SUPABASE_SERVICE_ROLE_KEY" in source_file.read_text(encoding="utf-8", errors="ignore"):
        raise SystemExit(f"Service-role key reference found in {source_file}")

print("Supabase contract passed: core tables, billing tables, RLS, owner-scoped reads, server-only writes, and no card data storage.")
