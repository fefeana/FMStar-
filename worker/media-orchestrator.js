/**
 * Real media calls for FMStar through OmniRoute.
 * OmniRoute owns model/combo execution, provider credentials, budgets and quotas.
 * FMStar never fans out or silently switches to another provider.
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
  const declaredMime = String(first?.mime_type || payload?.mime_type || "").toLowerCase();
  const formatMime = ({ mp3: "audio/mpeg", wav: "audio/wav", mp4: "video/mp4", webm: "video/webm" })[String(format || "").toLowerCase()] || null;
  const urlMime = typeof url === "string" && /\.mp4(?:$|[?#])/i.test(url) ? "video/mp4" : null;
  const mimeType = declaredMime || formatMime || urlMime || null;

  if (typeof url === "string" && /^https:\/\//i.test(url)) {
    return { state: "artifact_returned_unverified", artifact: { url, mime_type: mimeType, format, source: "omniroute" }, provider_job_id: providerJobId };
  }
  if (typeof base64 === "string" && base64.length > 0) {
    return { state: "artifact_returned_unverified", artifact: { b64_json: base64, mime_type: mimeType, format, source: "omniroute" }, provider_job_id: providerJobId };
  }
  if (providerJobId) {
    return { state: "provider_pending", artifact: null, provider_job_id: String(providerJobId) };
  }
  return { state: "invalid_provider_response", artifact: null, provider_job_id: null };
}

async function generateLyrics(env, input, apiKey, baseUrl) {
  const dialect = typeof input.dialect === "string" ? input.dialect.slice(0, 80) : "العربية الفصحى";
  const mood = typeof input.mood === "string" ? input.mood.slice(0, 120) : "سينمائي";
  const response = await fetch(baseUrl + "/v1/chat/completions", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "Authorization": "Bearer " + apiKey,
      "Idempotency-Key": "fmstar-lyrics-" + crypto.randomUUID()
    },
    body: JSON.stringify({
      model: "auto",
      temperature: 0.8,
      messages: [
        {
          role: "system",
          content: [
            "أنت كاتب أغانٍ عربي محترف.",
            "اكتب كلمات أغنية أصلية قابلة للغناء، لا تقتبس من أعمال معروفة.",
            "التزم باللهجة المطلوبة والمزاج الموسيقي.",
            "استخدم بنية واضحة: مقطع أول، لازمة، مقطع ثانٍ، جسر، ولازمة ختامية.",
            "أخرج الكلمات فقط دون شرح أو عناوين تقنية."
          ].join("\n")
        },
        {
          role: "user",
          content: "الفكرة: " + String(input.prompt || "").slice(0, 5000) +
            "\nاللهجة: " + dialect + "\nالمزاج: " + mood
        }
      ]
    })
  });
  if (!response.ok) {
    const detail = (await response.text()).slice(0, 600);
    const error = new Error("OmniRoute lyrics " + response.status + ": " + detail);
    error.status = response.status;
    error.code = classifyMediaFailure(response.status);
    if (lyrics) error.lyrics = lyrics;
    throw error;
  }
  const payload = await response.json();
  const lyrics = payload?.choices?.[0]?.message?.content;
  if (typeof lyrics !== "string" || !lyrics.trim()) {
    const error = new Error("OmniRoute returned empty song lyrics");
    error.status = 502;
    error.code = "invalid_lyrics_response";
    throw error;
  }
  return {
    text: lyrics.trim().slice(0, 12000),
    model: response.headers.get("X-OmniRoute-Model") || payload?.model || "auto",
    provider: response.headers.get("X-OmniRoute-Provider") || null,
    cost: response.headers.has("X-OmniRoute-Response-Cost")
      ? Number(response.headers.get("X-OmniRoute-Response-Cost"))
      : null
  };
}

export async function generateMedia(env, input, kind) {
  if (!["music", "video"].includes(kind)) throw new Error("Unsupported media kind");
  const baseUrl = String(env.OMNIROUTE_URL || "").trim().replace(/\/+$/, "");
  const apiKey = String(env.OMNIROUTE_API_KEY || "").trim();
  const model = String((kind === "music" ? env.OMNIROUTE_MUSIC_MODEL : env.OMNIROUTE_VIDEO_MODEL) || "").trim();
  if (!baseUrl || !apiKey) throw new Error("OmniRoute URL/API key is not configured");
  if (!model || model.toLowerCase() === "auto") {
    const error = new Error("Configure an OmniRoute media model or named combo for " + kind);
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

  let lyrics = null;
  let lyricsMeta = null;
  const instrumental = kind === "music" && Boolean(input.instrumental);
  if (kind === "music" && !instrumental) {
    if (typeof input.lyrics === "string" && input.lyrics.trim()) {
      lyrics = input.lyrics.trim().slice(0, 12000);
    } else {
      lyricsMeta = await generateLyrics(env, input, apiKey, baseUrl);
      lyrics = lyricsMeta.text;
    }
  }

  const musicPrompt = kind === "music" && lyrics
    ? prompt + "\n\nكلمات الأغنية — استخدمها في الغناء ولا تستبدلها:\n" + lyrics
    : prompt;
  const body = { model, prompt: musicPrompt };
  if (kind === "music") {
    const duration = Number(input.duration_seconds);
    if (Number.isFinite(duration)) body.duration = Math.min(300, Math.max(5, Math.round(duration)));
    body.instrumental = instrumental;
    body.is_instrumental = instrumental;
    if (lyrics) body.lyrics = lyrics;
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

  const mediaCost = response.headers.has("X-OmniRoute-Response-Cost")
    ? Number(response.headers.get("X-OmniRoute-Response-Cost"))
    : null;
  const totalCost = kind === "music" && lyricsMeta
    ? (mediaCost !== null && lyricsMeta.cost !== null ? mediaCost + lyricsMeta.cost : null)
    : mediaCost;

  return {
    id: crypto.randomUUID(),
    kind,
    state: result.state,
    created_at: new Date().toISOString(),
    provider_job_id: result.provider_job_id,
    artifact: result.artifact,
    lyrics,
    lyrics_routing: lyricsMeta ? {
      model: lyricsMeta.model,
      provider: lyricsMeta.provider
    } : null,
    routing: {
      model: response.headers.get("X-OmniRoute-Model") || model,
      provider: response.headers.get("X-OmniRoute-Provider") || null,
      request_id: response.headers.get("X-OmniRoute-Request-Id") || null,
      decision: response.headers.get("X-OmniRoute-Decision") || null,
      latency_ms: Number(response.headers.get("X-OmniRoute-Latency-Ms")) || Date.now() - started
    },
    cost: {
      estimated_usd: totalCost,
      media_estimated_usd: mediaCost,
      lyrics_estimated_usd: lyricsMeta?.cost ?? null,
      source: "OmniRoute response headers",
      warning: "Missing or zero telemetry is not proof of free usage. OmniRoute's configured budget and provider quota are authoritative."
    },
    note: result.state === "provider_pending"
      ? "The provider accepted the request. Polling is not exposed until this OmniRoute deployment documents a provider-specific status contract."
      : "Provider returned a media artifact reference. The file has not yet been downloaded, decoded, or verified for final export. Vocal support depends on the selected OmniRoute model/combo."
  };
}
