import test from "node:test";
import assert from "node:assert/strict";
import {
  verifySupabaseAccessToken,
  authorizeTaskOwner,
  rejectSpoofedUserId,
  parseJsonWithLimit,
  consumeRateLimit
} from "../../worker/security/auth.js";

const URL = "https://test-project.supabase.co";
const USER_A = "11111111-1111-4111-8111-111111111111";
const USER_B = "22222222-2222-4222-8222-222222222222";
const NOW = 1_800_000_000;

function token(claims) {
  const enc = (value) => Buffer.from(JSON.stringify(value)).toString("base64url");
  return enc({ alg: "HS256", typ: "JWT" }) + "." + enc(claims) + ".test-signature";
}
function requestWithToken(value) {
  return new Request("https://worker.test/api/v1/tasks/test", {
    headers: value ? { Authorization: "Bearer " + value } : {}
  });
}
function validClaims(overrides = {}) {
  return {
    iss: URL + "/auth/v1",
    sub: USER_A,
    aud: "authenticated",
    exp: NOW + 600,
    ...overrides
  };
}
const env = {
  SUPABASE_URL: URL,
  SUPABASE_PUBLISHABLE_KEY: "test-publishable-key"
};
function authFetch(userId = USER_A, status = 200) {
  return async (url, options) => {
    assert.equal(url, URL + "/auth/v1/user");
    assert.equal(options.headers.apikey, "test-publishable-key");
    return new Response(JSON.stringify({ id: userId }), {
      status, headers: { "Content-Type": "application/json" }
    });
  };
}

test("1 Missing Token -> 401", async () => {
  const result = await verifySupabaseAccessToken(requestWithToken(null), env, authFetch(), NOW);
  assert.equal(result.status, 401);
});

test("2 Invalid Token -> 401", async () => {
  const result = await verifySupabaseAccessToken(requestWithToken("not.a.jwt"), env, authFetch(), NOW);
  assert.equal(result.status, 401);
});

test("3 Expired Token -> 401", async () => {
  const jwt = token(validClaims({ exp: NOW - 1 }));
  const result = await verifySupabaseAccessToken(requestWithToken(jwt), env, authFetch(), NOW);
  assert.equal(result.status, 401);
});

test("4 Wrong Issuer -> 401", async () => {
  const jwt = token(validClaims({ iss: "https://attacker.invalid/auth/v1" }));
  const result = await verifySupabaseAccessToken(requestWithToken(jwt), env, authFetch(), NOW);
  assert.equal(result.status, 401);
});

test("5 User A reads own task -> owner allowed", () => {
  assert.deepEqual(authorizeTaskOwner({ id: "task-a", user_id: USER_A }, USER_A), { ok: true });
});

test("6 User B reads User A task -> 404 (non-disclosing denial)", () => {
  const result = authorizeTaskOwner({ id: "task-a", user_id: USER_A }, USER_B);
  assert.equal(result.status, 404);
});

test("7 User B modifies User A task -> denied", () => {
  assert.equal(authorizeTaskOwner({ id: "task-a", user_id: USER_A }, USER_B).ok, false);
});

test("8 User B deletes User A task -> denied", () => {
  assert.equal(authorizeTaskOwner({ id: "task-a", user_id: USER_A }, USER_B).ok, false);
});

test("9 Spoofed user_id -> rejected", () => {
  assert.equal(rejectSpoofedUserId({ prompt: "hello", user_id: USER_B }).status, 400);
  assert.equal(rejectSpoofedUserId({ prompt: "hello" }).ok, true);
});

test("10 Invalid JSON -> 400", async () => {
  const result = await parseJsonWithLimit(new Request("https://worker.test", {
    method: "POST", body: "{bad"
  }));
  assert.equal(result.status, 400);
});

test("11 Oversized Request -> 413", async () => {
  const result = await parseJsonWithLimit(new Request("https://worker.test", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ prompt: "x".repeat(100) })
  }), 32);
  assert.equal(result.status, 413);
});

test("12 Rate Limit -> 429", async () => {
  const values = new Map([["security-rate:test-key:30000", "2"]]);
  const kv = {
    async get(key) { return values.get(key) || null; },
    async put(key, value) { values.set(key, value); }
  };
  const result = await consumeRateLimit(kv, "test-key", 2, 30000);
  assert.equal(result.status, 429);
});

test("JWT must be confirmed by Supabase Auth /user, not decoded claims alone", async () => {
  const jwt = token(validClaims());
  const result = await verifySupabaseAccessToken(requestWithToken(jwt), env, authFetch(USER_B), NOW);
  assert.equal(result.status, 401);
});

test("Auth network failure fails closed with 503", async () => {
  const jwt = token(validClaims());
  const result = await verifySupabaseAccessToken(requestWithToken(jwt), env, async () => {
    throw new Error("offline");
  }, NOW);
  assert.equal(result.status, 503);
});
