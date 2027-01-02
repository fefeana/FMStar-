/**
 * Real media calls for FMStar through OmniRoute.
 * Model IDs are operator-configured because OmniRoute's media routes require
 * provider-prefixed IDs. Provider credentials, quotas and budget decisions stay
 * inside OmniRoute; FMStar never retries against another provider.
 */
export function classifyMediaFailure(status) {
  if (status === 402) return "budget_blocked";
  if (status === 429) return "quota_blocked";
  if (status === 401 || status === 403) return "provider_auth_blocked";
  if (status >= 500) return "provider_unavailable";
  return "media_provider_failed";
}

export function extractMediaResult(payload, kind) {
  const first = Array.isArray(payload?.data) ? payload.data[0] : null;
  const url = first?.url || first?.video_url || first?.audio_url ||
    payload?.url || payload?.video_url || payload?.audio_url || payload?.output_url || null;
  const base64 = first?.b64_json || payload?.b64_json || null;
  const format = first?.format || payload?.format || null;
  const providerJobId = first?.id || first?.task_id || payload?.id || payload?.task_id || null;
  const mimeType = kind === "video"
    ? (format === "mp4" ? "video/mp4" : "video/mp4")
    : (format === "wav" ? "audio/wav" : "audio/mpeg");

  if (typeof url === "string" && /^https:\/\//i.test(url)) {
    return { state: "completed", artifact: { url, mime_type: mimeType, format, source: "omniroute" }, provider_job_id: providerJobId };
  }
  if (typeof base64 === "string" && base64.length > 0) {
    return { state: "completed", artifact: { b64_json: base64, mime_type: mimeType, format, source: "omniroute" }, provider_job_id: providerJobId };
  }
  if (providerJobId) {
    return { state: "provider_pending", artifact: null, provider_job_id: String(providerJobId) };
  }
  return { state: "invalid_provider_response", artifact: null, provider_job_id: null };
}

export async function generateMedia(env, input, kind) {
  if (!["music", "video"].includes(kind)) throw new Error("Unsupported media kind");
  const baseUrl = String(env.OMNIROUTE_URL || "").trim().replace(/\/+$/, "");
  const apiKey = String(env.OMNIROUTE_API_KEY || "").trim();
  const model = String((kind === "music" ? env.OMNIROUTE_MUSIC_MODEL : env.OMNIROUTE_VIDEO_MODEL) || "").trim();
  if (!baseUrl || !apiKey) throw new Error("OmniRoute URL/API key is not configured");
  if (!model || !model.includes("/") || model.toLowerCase() === "auto") {
    const error = new Error("Configure an OmniRoute provider-prefixed media model for " + kind);
    error.code = "media_model_not_configured";
    error.status = 503;
    throw error;
  }

  const prompt = typeof input.prompt === "string" ? input.prompt.trim().slice(0, 6000) : "";
  if (!prompt) {
    const error = new Error("prompt is required");
    error.status = 400;
    throw error;
  }

  const body = { model, prompt };
  if (kind === "music") {
    const duration = Number(input.duration_seconds);
    if (Number.isFinite(duration)) body.duration = Math.min(300, Math.max(5, Math.round(duration)));
    body.instrumental = Boolean(input.instrumental);
    if (typeof input.lyrics === "string" && input.lyrics.trim()) body.lyrics = input.lyrics.trim().slice(0, 12000);
  } else {
    const duration = Number(input.duration_seconds);
    if (Number.isFinite(duration)) body.duration = Math.min(20, Math.max(2, Math.round(duration)));
    if (typeof input.image_url === "string" && /^https:\/\//i.test(input.image_url)) {
      body.image_url = input.image_url;
    }
  }

  const started = Date.now();
  const response = await fetch(baseUrl + (kind === "music" ? "/v1/music/generations" : "/v1/videos/generations"), {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "Authorization": "Bearer " + apiKey,
      "Idempotency-Key": "fmstar-" + kind + "-" + crypto.randomUUID()
    },
    body: JSON.stringify(body)
  });

  if (!response.ok) {
    const detail = (await response.text()).slice(0, 600);
    const error = new Error("OmniRoute " + response.status + ": " + detail);
    error.status = response.status;
    error.code = classifyMediaFailure(response.status);
    throw error;
  }

  const payload = await response.json();
  const result = extractMediaResult(payload, kind);
  if (result.state === "invalid_provider_response") {
    const error = new Error("OmniRoute returned no media URL, media bytes, or provider job ID");
    error.code = "invalid_provider_response";
    error.status = 502;
    throw error;
  }

  return {
    id: crypto.randomUUID(),
    kind,
    state: result.state,
    created_at: new Date().toISOString(),
    provider_job_id: result.provider_job_id,
    artifact: result.artifact,
    routing: {
      model: response.headers.get("X-OmniRoute-Model") || model,
      provider: response.headers.get("X-OmniRoute-Provider") || null,
      request_id: response.headers.get("X-OmniRoute-Request-Id") || null,
      decision: response.headers.get("X-OmniRoute-Decision") || null,
      latency_ms: Number(response.headers.get("X-OmniRoute-Latency-Ms")) || Date.now() - started
    },
    cost: {
      estimated_usd: response.headers.has("X-OmniRoute-Response-Cost")
        ? Number(response.headers.get("X-OmniRoute-Response-Cost"))
        : null,
      source: "OmniRoute response headers",
      warning: "Missing or zero telemetry is not proof of free usage. OmniRoute's configured budget and provider quota are authoritative."
    },
    note: result.state === "provider_pending"
      ? "The provider accepted the request. Polling is not exposed until this OmniRoute deployment documents a provider-specific status contract."
      : "Provider returned a media artifact descriptor. The file must still be downloaded and validated before final export."
  };
}
