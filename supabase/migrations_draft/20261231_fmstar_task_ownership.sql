-- DRAFT ONLY — DO NOT APPLY TO PRODUCTION.
-- Review the actual fmstar_tasks schema, existing grants, policies, triggers,
-- legacy rows and backup/rollback plan before any execution.
-- user_id remains nullable until legacy tasks have an explicitly verified owner.
BEGIN;

ALTER TABLE public.fmstar_tasks
  ADD COLUMN IF NOT EXISTS user_id uuid NULL
  REFERENCES auth.users(id) ON DELETE RESTRICT;

CREATE INDEX IF NOT EXISTS fmstar_tasks_user_id_created_at_idx
  ON public.fmstar_tasks (user_id, created_at DESC);

ALTER TABLE public.fmstar_tasks ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_policies
    WHERE schemaname = 'public'
      AND tablename = 'fmstar_tasks'
      AND policyname = 'fmstar_tasks_select_own'
  ) THEN
    CREATE POLICY fmstar_tasks_select_own
      ON public.fmstar_tasks
      FOR SELECT TO authenticated
      USING (user_id = (SELECT auth.uid()));
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_policies
    WHERE schemaname = 'public'
      AND tablename = 'fmstar_tasks'
      AND policyname = 'fmstar_tasks_insert_own'
  ) THEN
    CREATE POLICY fmstar_tasks_insert_own
      ON public.fmstar_tasks
      FOR INSERT TO authenticated
      WITH CHECK (user_id = (SELECT auth.uid()));
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_policies
    WHERE schemaname = 'public'
      AND tablename = 'fmstar_tasks'
      AND policyname = 'fmstar_tasks_update_own'
  ) THEN
    CREATE POLICY fmstar_tasks_update_own
      ON public.fmstar_tasks
      FOR UPDATE TO authenticated
      USING (user_id = (SELECT auth.uid()))
      WITH CHECK (user_id = (SELECT auth.uid()));
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_policies
    WHERE schemaname = 'public'
      AND tablename = 'fmstar_tasks'
      AND policyname = 'fmstar_tasks_delete_own'
  ) THEN
    CREATE POLICY fmstar_tasks_delete_own
      ON public.fmstar_tasks
      FOR DELETE TO authenticated
      USING (user_id = (SELECT auth.uid()));
  END IF;
END $$;

-- IMPORTANT:
-- 1) service_role bypasses RLS. Keep it server-only; never put it in browser,
--    Flutter assets, APK resources, logs, or GitHub.
-- 2) Current Worker uses service_role for task operations. These policies
--    DO NOT secure those calls until Worker is separately migrated to user JWT
--    or an audited server-side owner filter.
-- 3) Do not set user_id NOT NULL until legacy rows are reconciled safely.
-- 4) Before enabling UPDATE/DELETE for authenticated users, review column
--    grants and restrict mutable fields to a safe allowlist.
-- 5) This file is not wired to an automatic migration runner.
COMMIT;
