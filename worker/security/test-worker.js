/**
 * TEST-ONLY HTTP Worker adapter.
 * Never imported by worker/index.js and never configured in wrangler.toml.
 * Uses a fake Supabase Auth endpoint and in-memory task store only.
 */
import {
  verifySupabaseAccessToken,
  authorizeTaskOwner,
  rejectSpoofedUserId,
  parseJsonWithLimit
} from "./auth.js";

const headers = { "Content-Type": "application/json", "Cache-Control": "no-store" };
const reply = (body, status) => new Response(JSON.stringify(body), { status, headers });

export function createTestWorker({ tasks = new Map(), tokenUsers = new Map(), authUnavailable = false } = {}) {
  // Simulates a privileged service_role-backed data store.
  const privilegedStore = tasks;

  async function fakeSupabaseAuth(url, options) {
    if (authUnavailable) throw new Error("mock Supabase unavailable");
    if (!String(url).endsWith("/auth/v1/user")) return new Response("not found", { status: 404 });
    const token = (options?.headers?.Authorization || "").replace(/^Bearer\\s+/i, "");
    const userId = tokenUsers.get(token);
    if (!userId) return new Response(JSON.stringify({ message: "invalid token" }), { status: 401 });
    return new Response(JSON.stringify({ id: userId }), {
      status: 200, headers: { "Content-Type": "application/json" }
    });
  }

  return {
    async fetch(request) {
      const url = new URL(request.url);
      if (!url.pathname.startsWith("/__test/")) return reply({ error: "not found" }, 404);

      const auth = await verifySupabaseAccessToken(
        request,
        { SUPABASE_URL: "https://isolated-test.supabase.co", SUPABASE_PUBLISHABLE_KEY: "test-public-key" },
        fakeSupabaseAuth
      );
      if (!auth.ok) return reply({ error: auth.error }, auth.status);

      if (url.pathname === "/__test/tasks" && request.method === "POST") {
        const parsed = await parseJsonWithLimit(request, 4096);
        if (!parsed.ok) return reply({ error: parsed.error }, parsed.status);
        if (!parsed.value || typeof parsed.value.prompt !== "string" || !parsed.value.prompt.trim()) {
          return reply({ error: "prompt_required" }, 400);
        }
        const spoof = rejectSpoofedUserId(parsed.value);
        if (!spoof.ok) return reply({ error: spoof.error }, spoof.status);
        const id = crypto.randomUUID();
        const task = { id, prompt: parsed.value.prompt, user_id: auth.user.id, status: "pending" };
        privilegedStore.set(id, task);
        return reply({ ok: true, task }, 202);
      }

      const match = url.pathname.match(/^\\/__test\\/tasks\\/([0-9a-f-]+)$/i);
      if (!match) return reply({ error: "not_found" }, 404);
      const task = privilegedStore.get(match[1]);
      if (!task) return reply({ error: "task_not_found" }, 404);

      // Must remain enforced even though the simulated backing store is privileged.
      const owner = authorizeTaskOwner(task, auth.user.id);
      if (!owner.ok) return reply({ error: owner.error }, owner.status);

      if (request.method === "GET") return reply({ ok: true, task }, 200);
      if (request.method === "PATCH") {
        const parsed = await parseJsonWithLimit(request, 4096);
        if (!parsed.ok) return reply({ error: parsed.error }, parsed.status);
        if (!parsed.value || Object.prototype.hasOwnProperty.call(parsed.value, "user_id")) {
          return reply({ error: "user_id_is_server_managed" }, 400);
        }
        task.prompt = typeof parsed.value.prompt === "string" ? parsed.value.prompt : task.prompt;
        return reply({ ok: true, task }, 200);
      }
      if (request.method === "DELETE") {
        privilegedStore.delete(match[1]);
        return new Response(null, { status: 204 });
      }
      return reply({ error: "method_not_allowed" }, 405);
    }
  };
}

/** Mock policy evaluator only; does not execute PostgreSQL or real RLS. */
export function mockRlsAllows({ operation, role, row, authUid, newRow = row }) {
  if (role === "service_role") return true;
  if (role !== "authenticated" || !authUid) return false;
  if (operation === "SELECT" || operation === "DELETE") return row?.user_id === authUid;
  if (operation === "INSERT") return newRow?.user_id === authUid;
  if (operation === "UPDATE") return row?.user_id === authUid && newRow?.user_id === authUid;
  return false;
}
