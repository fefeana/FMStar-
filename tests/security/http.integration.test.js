import test, { before, after } from "node:test";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { createTestWorker, mockRlsAllows } from "../../worker/security/test-worker.js";

const A = "11111111-1111-4111-8111-111111111111";
const B = "22222222-2222-4222-8222-222222222222";
const ISS = "https://isolated-test.supabase.co/auth/v1";
const now = Math.floor(Date.now() / 1000);
const makeToken = (sub, overrides = {}) => {
  const b64 = (x) => Buffer.from(JSON.stringify(x)).toString("base64url");
  return b64({ alg: "HS256", typ: "JWT" }) + "." +
    b64({ iss: ISS, sub, aud: "authenticated", exp: now + 3600, ...overrides }) + ".fake-signature";
};
const tokenA = makeToken(A);
const tokenB = makeToken(B);
const tokenExpired = makeToken(A, { exp: now - 10 });
const tokenWrongIssuer = makeToken(A, { iss: "https://wrong.invalid/auth/v1" });
const tokenInvalid = makeToken(A) + "invalid";
const tokenUsers = new Map([[tokenA, A], [tokenB, B]]);
const worker = createTestWorker({ tokenUsers });

let server, base, taskA;
before(async () => {
  server = createServer(async (req, res) => {
    try {
      const chunks = [];
      for await (const chunk of req) chunks.push(chunk);
      const body = Buffer.concat(chunks);
      const request = new Request("http://127.0.0.1" + req.url, {
        method: req.method,
        headers: req.headers,
        body: ["GET", "HEAD"].includes(req.method) ? undefined : body
      });
      const response = await worker.fetch(request, {}, { waitUntil() {} });
      res.writeHead(response.status, Object.fromEntries(response.headers.entries()));
      res.end(response.body ? Buffer.from(await response.arrayBuffer()) : undefined);
    } catch (e) {
      res.writeHead(500, { "content-type": "application/json" });
      res.end(JSON.stringify({ error: String(e) }));
    }
  });
  await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
  base = "http://127.0.0.1:" + server.address().port;
});
after(async () => {
  if (server) await new Promise(resolve => server.close(resolve));
});
const auth = token => token ? { Authorization: "Bearer " + token } : {};
const post = (token, body) => fetch(base + "/__test/tasks", {
  method: "POST", headers: { ...auth(token), "Content-Type": "application/json" },
  body: JSON.stringify(body)
});

test("HTTP Missing JWT -> 401", async () => {
  const r = await post(null, { prompt: "task A" }); assert.equal(r.status, 401);
});
test("HTTP Invalid JWT -> 401", async () => {
  const r = await post(tokenInvalid, { prompt: "task A" }); assert.equal(r.status, 401);
});
test("HTTP Expired JWT -> 401", async () => {
  const r = await post(tokenExpired, { prompt: "task A" }); assert.equal(r.status, 401);
});
test("HTTP Wrong Issuer -> 401", async () => {
  const r = await post(tokenWrongIssuer, { prompt: "task A" }); assert.equal(r.status, 401);
});
test("HTTP User A creates task -> 202", async () => {
  const r = await post(tokenA, { prompt: "private task from A" });
  assert.equal(r.status, 202);
  const data = await r.json();
  assert.equal(data.task.user_id, A);
  taskA = data.task.id;
});
test("HTTP User A reads own task -> 200", async () => {
  const r = await fetch(base + "/__test/tasks/" + taskA, { headers: auth(tokenA) });
  assert.equal(r.status, 200);
});
test("HTTP User B reads A task -> 404", async () => {
  const r = await fetch(base + "/__test/tasks/" + taskA, { headers: auth(tokenB) });
  assert.equal(r.status, 404);
});
test("HTTP User B modifies A task -> denied", async () => {
  const r = await fetch(base + "/__test/tasks/" + taskA, {
    method: "PATCH", headers: { ...auth(tokenB), "Content-Type": "application/json" },
    body: JSON.stringify({ prompt: "takeover" })
  });
  assert.equal(r.status, 404);
});
test("HTTP User B deletes A task -> denied", async () => {
  const r = await fetch(base + "/__test/tasks/" + taskA, { method: "DELETE", headers: auth(tokenB) });
  assert.equal(r.status, 404);
  const ownerStillReads = await fetch(base + "/__test/tasks/" + taskA, { headers: auth(tokenA) });
  assert.equal(ownerStillReads.status, 200);
});
test("HTTP spoofed user_id -> rejected", async () => {
  const r = await post(tokenA, { prompt: "spoof", user_id: B });
  assert.equal(r.status, 400);
});
test("HTTP Supabase unavailable -> 503", async () => {
  const unavailable = createTestWorker({ tokenUsers, authUnavailable: true });
  const r = await unavailable.fetch(new Request("https://worker.test/__test/tasks", {
    method: "POST", headers: { Authorization: "Bearer " + tokenA, "Content-Type": "application/json" },
    body: JSON.stringify({ prompt: "offline" })
  }));
  assert.equal(r.status, 503);
});
test("Privileged service_role store does not bypass Worker task ownership", async () => {
  const r = await fetch(base + "/__test/tasks/" + taskA, { headers: auth(tokenB) });
  assert.equal(r.status, 404);
});
test("Mock RLS allows SELECT only for row owner", () => {
  const row = { id: "task-a", user_id: A };
  assert.equal(mockRlsAllows({ operation: "SELECT", role: "authenticated", row, authUid: A }), true);
  assert.equal(mockRlsAllows({ operation: "SELECT", role: "authenticated", row, authUid: B }), false);
});
test("Mock RLS denies cross-owner INSERT and UPDATE", () => {
  assert.equal(mockRlsAllows({ operation: "INSERT", role: "authenticated", row: null, authUid: A, newRow: { user_id: B } }), false);
  assert.equal(mockRlsAllows({ operation: "UPDATE", role: "authenticated", row: { user_id: A }, authUid: B, newRow: { user_id: A } }), false);
});
test("Mock RLS demonstrates service_role bypass (not a production RLS test)", () => {
  assert.equal(mockRlsAllows({ operation: "SELECT", role: "service_role", row: { user_id: A }, authUid: B }), true);
});
