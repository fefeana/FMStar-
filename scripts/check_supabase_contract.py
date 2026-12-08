from pathlib import Path
import re

migration = Path("supabase/migrations/202612090001_initial_fmstar_schema.sql").read_text(encoding="utf-8")
expected_tables = (
    "profiles", "projects", "creations", "assets",
    "generation_jobs", "job_events", "library_items", "provider_connections",
)
for table in expected_tables:
    if not re.search(rf"create table public\.{table}\s*\(", migration, re.I):
        raise SystemExit(f"Missing Supabase table: {table}")
    if not re.search(rf"alter table public\.{table} enable row level security", migration, re.I):
        raise SystemExit(f"RLS is not enabled for: {table}")

if migration.count("default auth.uid()") != 6:
    raise SystemExit("Expected auth.uid() ownership defaults on all six owner-scoped tables")

for table in ("projects", "creations", "assets", "generation_jobs"):
    if not re.search(rf"create policy .* on public\.{table}\s+for select to authenticated using \(\(select auth\.uid\(\)\) = owner_id\)", migration, re.I | re.S):
        raise SystemExit(f"Missing owner-scoped SELECT policy for: {table}")

if re.search(r"create policy .* on public\.provider_connections", migration, re.I):
    raise SystemExit("provider_connections must not have a browser-facing policy")
for source_file in Path("frontend/src").rglob("*"):
    if source_file.is_file() and "SUPABASE_SERVICE_ROLE_KEY" in source_file.read_text(encoding="utf-8", errors="ignore"):
        raise SystemExit(f"Service-role key reference found in {source_file}")

print("Supabase migration contract passed: expected tables, RLS, owner policies, and server-only provider metadata.")
