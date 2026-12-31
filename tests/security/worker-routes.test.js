import test, { before, after } from "node:test";
import assert from "node:assert/strict";
import fmstarWorker from "../../worker/index.js";

const originalFetch = globalThis.fetch;
const counters = new Map();
const kv = {
  async get(key) { return counters.get(key) || null; },
  async put(key, value) { counters.set(key, value); }
};
const env = {
  FMSTAR_KV: kv,
  SUPABASE_URL: "https://stub-supabase.invalid",
  SUPABASE_SERVICE_KEY: "test-only-not-a-real-secret"
};

before(() => {
  globalThis.fetch = async (url) => {
    if (String(url).includes("/rest/v1/fmstar_tasks")) {
      return new Response("[]", { status: 200, headers: { "Content-Type": "application/json" } });
    }
    throw new Error("Unexpected external request in route contract test");
  };
});
after(() => { globalThis.fetch = originalFetch; });

test("Original GET /health route remains available", async () => {
  const r = await fmstarWorker.fetch(new Request("https://worker.test/health"), env, {});
  assert.equal(r.status, 200);
  assert.equal((await r.json()).status, "online");
});
test("Original GET /health/upstream route remains available", async () => {
  const r = await fmstarWorker.fetch(new Request("https://worker.test/health/upstream"), env, {});
  assert.equal(r.status, 503);
  assert.equal((await r.json()).service, "OmniRoute");
});
test("Original task status route is still routed to Supabase lookup", async () => {
  const id = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
  const r = await fmstarWorker.fetch(new Request("https://worker.test/api/v1/tasks/" + id), env, {});
  assert.equal(r.status, 404);
  assert.equal((await r.json()).error, "Task not found");
});
for (const path of ["/api/v1/studio/generate", "/api/generate", "/api/v1/bridge/run"]) {
  test("Original POST route remains recognized: " + path, async () => {
    const r = await fmstarWorker.fetch(new Request("https://worker.test" + path, {
      method: "POST",
      headers: { "Content-Type": "application/json", "CF-Connecting-IP": "127.0.0.1" },
      body: "{}"
    }), env, { waitUntil() {} });
    assert.equal(r.status, 400);
    assert.equal((await r.json()).error, "prompt is required");
  });
}
test("Original root redirect remains unchanged", async () => {
  const r = await fmstarWorker.fetch(new Request("https://worker.test/"), env, {});
  assert.equal(r.status, 302);
  assert.equal(r.headers.get("Location"), "https://fefeana.github.io/FMStar-/");
});
