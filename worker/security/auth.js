/**
 * Staged FMStar security primitives.
 *
 * IMPORTANT: This module is deliberately NOT imported by worker/index.js.
 * It is a testable preparation layer only. Production routes remain unchanged
 * until a separately approved integration and migration window.
 */

function decodeJwtPayload(token) {
  const parts = token.split(".");
  if (parts.length !== 3) return null;
  try {
    const normalized = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const padded = normalized + "=".repeat((4 - normalized.length % 4) % 4);
    return JSON.parse(atob(padded));
  } catch {
    return null;
  }
}

/**
 * Supabase Auth's /auth/v1/user endpoint performs server-side token
 * verification. Decoded claims below are only preflight checks; they are
 * never trusted as identity until /user confirms the token.
 */
export async function verifySupabaseAccessToken(
  request,
  env,
  fetchImpl = fetch,
  nowSeconds = Math.floor(Date.now() / 1000)
) {
  const header = request.headers.get("Authorization") || "";
  const match = header.match(/^Bearer\s+([^\s]+)$/i);
  if (!match) return { ok: false, status: 401, error: "missing_or_malformed_token" };

  const token = match[1];
  const claims = decodeJwtPayload(token);
  if (!claims) return { ok: false, status: 401, error: "invalid_token" };

  const baseUrl = String(env.SUPABASE_URL || "").replace(/\/+$/, "");
  if (!baseUrl) return { ok: false, status: 503, error: "auth_not_configured" };

  if (claims.iss !== baseUrl + "/auth/v1") {
    return { ok: false, status: 401, error: "wrong_issuer" };
  }
  if (!Number.isFinite(claims.exp) || claims.exp <= nowSeconds) {
    return { ok: false, status: 401, error: "expired_token" };
  }
  const audiences = Array.isArray(claims.aud) ? claims.aud : [claims.aud];
  if (!audiences.includes("authenticated") || typeof claims.sub !== "string") {
    return { ok: false, status: 401, error: "invalid_claims" };
  }

  const apiKey = env.SUPABASE_PUBLISHABLE_KEY || env.SUPABASE_ANON_KEY;
  if (!apiKey) return { ok: false, status: 503, error: "auth_not_configured" };

  let response;
  try {
    response = await fetchImpl(baseUrl + "/auth/v1/user", {
      method: "GET",
      headers: { apikey: apiKey, Authorization: "Bearer " + token }
    });
  } catch {
    return { ok: false, status: 503, error: "auth_unavailable" };
  }
  if (!response.ok) return { ok: false, status: 401, error: "invalid_token" };

  let user;
  try {
    user = await response.json();
  } catch {
    return { ok: false, status: 401, error: "invalid_auth_response" };
  }
  if (!user || typeof user.id !== "string" || user.id !== claims.sub) {
    return { ok: false, status: 401, error: "identity_mismatch" };
  }
  return { ok: true, user: { id: user.id } };
}

export function authorizeTaskOwner(task, userId) {
  if (!task || !userId || task.user_id !== userId) {
    return { ok: false, status: 404, error: "task_not_found" };
  }
  return { ok: true };
}

export function rejectSpoofedUserId(body) {
  return Object.prototype.hasOwnProperty.call(body || {}, "user_id")
    ? { ok: false, status: 400, error: "user_id_is_server_managed" }
    : { ok: true };
}

export async function parseJsonWithLimit(request, maxBytes = 1024 * 1024) {
  const declaredLength = Number(request.headers.get("Content-Length") || 0);
  if (declaredLength > maxBytes) {
    return { ok: false, status: 413, error: "request_too_large" };
  }
  if (!request.body) return { ok: false, status: 400, error: "invalid_json" };
  const reader = request.body.getReader();
  const chunks = [];
  let total = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      total += value.byteLength;
      if (total > maxBytes) {
        await reader.cancel();
        return { ok: false, status: 413, error: "request_too_large" };
      }
      chunks.push(value);
    }
  } catch {
    return { ok: false, status: 400, error: "invalid_json" };
  }
  const bytes = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    bytes.set(chunk, offset);
    offset += chunk.byteLength;
  }
  const raw = new TextDecoder().decode(bytes);
  try {
    return { ok: true, value: JSON.parse(raw) };
  } catch {
    return { ok: false, status: 400, error: "invalid_json" };
  }
}

/**
 * KV get/put counter is best-effort only: Workers KV is eventually consistent
 * and increments are not atomic. Do not treat this as a strict abuse-control
 * boundary; use a Durable Object or upstream rate limiter for production.
 */
export async function consumeRateLimit(kv, key, limit = 10, minute = Math.floor(Date.now() / 60000)) {
  if (!kv) return { ok: false, status: 503, error: "rate_limiter_unavailable" };
  const storageKey = "security-rate:" + key + ":" + minute;
  const count = Number(await kv.get(storageKey) || "0");
  if (count >= limit) return { ok: false, status: 429, error: "rate_limit_exceeded" };
  await kv.put(storageKey, String(count + 1), { expirationTtl: 120 });
  return { ok: true, remaining: limit - count - 1 };
}
