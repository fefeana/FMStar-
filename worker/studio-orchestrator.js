/**
 * FMStar AI Studio orchestration primitives.
 * OmniRoute owns provider selection, quota enforcement, and upstream fallback.
 * This module never fans out requests or silently changes to a paid provider.
 */

export const STUDIO_STAGE_DEFINITIONS = [
  { id: "creative_direction", label: "Creative direction", required: true },
  { id: "lyrics", label: "Original lyrics", required: true },
  { id: "composition", label: "Music composition", required: true },
  { id: "vocals", label: "Sung vocals", required: true },
  { id: "storyboard", label: "Storyboard", required: true },
  { id: "images", label: "Scene images", required: true },
  { id: "video", label: "Video shots", required: true },
  { id: "edit_export", label: "Edit and MP4 export", required: true }
];

export function classifyProviderFailure(status) {
  if (status === 402) return "budget_blocked";
  if (status === 429) return "quota_blocked";
  if (status === 401 || status === 403) return "provider_auth_blocked";
  if (status >= 500) return "provider_unavailable";
  return "provider_failed";
}

export function parseModelJson(content) {
  if (typeof content !== "string" || !content.trim()) {
    throw new Error("OmniRoute returned an empty creative plan");
  }
  const cleaned = content.trim()
    .replace(/^\u0060\u0060\u0060(?:json)?\s*/i, "")
    .replace(/\s*\u0060\u0060\u0060$/i, "");
  const parsed = JSON.parse(cleaned);
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error("Creative plan must be a JSON object");
  }
  if (!Array.isArray(parsed.scenes) || parsed.scenes.length < 1) {
    throw new Error("Creative plan must contain at least one scene");
  }
  if (!parsed.creative_bible || typeof parsed.creative_bible !== "object") {
    throw new Error("Creative plan is missing its continuity bible");
  }
  return parsed;
}

export function buildStageManifest() {
  return STUDIO_STAGE_DEFINITIONS.map((stage) => ({
    ...stage,
    status: "queued",
    attempts: 0,
    artifact: null,
    error: null
  }));
}

/**
 * Validates artifact metadata before a stage can be marked done.
 * This is a descriptor check, not a substitute for downloading/decoding media.
 */
export function validateArtifactDescriptor(artifact, expectedKind) {
  if (!artifact || typeof artifact !== "object") return { valid: false, reason: "missing_artifact" };
  let url;
  try {
    url = new URL(String(artifact.url || ""));
  } catch {
    return { valid: false, reason: "invalid_url" };
  }
  if (url.protocol !== "https:") return { valid: false, reason: "https_required" };
  const mime = String(artifact.mime_type || "").toLowerCase();
  const bytes = Number(artifact.bytes);
  const kindPrefix = expectedKind === "video" ? "video/" :
    expectedKind === "audio" ? "audio/" :
    expectedKind === "image" ? "image/" : "";
  if (!kindPrefix || !mime.startsWith(kindPrefix)) return { valid: false, reason: "mime_mismatch" };
  if (!Number.isFinite(bytes) || bytes <= 0) return { valid: false, reason: "empty_artifact" };
  return { valid: true, reason: null };
}

function safeString(value, maxLength, fallback = "") {
  return typeof value === "string" ? value.trim().slice(0, maxLength) : fallback;
}

export async function createStudioPlan(env, input, ownerId = null) {
  const baseUrl = safeString(env.OMNIROUTE_URL, 500).replace(/\/+$/, "");
  if (!baseUrl || !env.OMNIROUTE_API_KEY) {
    throw new Error("OmniRoute URL or API key is not configured");
  }
  if (!env.FMSTAR_KV) {
    throw new Error("FMSTAR_KV is required for creative memory and plan persistence");
  }

  const brief = {
    idea: safeString(input.prompt, 6000),
    dialect: safeString(input.dialect, 80, "العربية الفصحى"),
    mood: safeString(input.mood, 120, "سينمائي"),
    duration_minutes: Math.min(8, Math.max(1, Number(input.duration_minutes) || 3)),
    quality: safeString(input.quality, 20, "1080p"),
    image_url: safeString(input.image_url, 2000) || null
  };
  if (!brief.idea) throw new Error("prompt is required");

  const systemPrompt = [
    "أنت المخرج الإبداعي الرئيسي لاستوديو FMStar للموسيقى والسينما.",
    "أنشئ خطة إنتاج أصلية ومتماسكة باللغة العربية، والتزم بلهجة المستخدم.",
    "لا تدّع أن الصوت أو الفيديو قد أُنتج؛ أنت تكتب خطة إنتاج فقط.",
    "أعد JSON صالحاً فقط دون Markdown وفق المفاتيح:",
    "title, logline, genre, mood, lyrics_brief, music_brief, vocal_brief,",
    "creative_bible { protagonist, appearance, wardrobe, locations, color_palette, continuity_rules },",
    "scenes [{ scene_number, duration_seconds, visual_description, camera, lighting, action, transition, music_cue }].",
    "اجعل المشاهد متصلة درامياً، وحافظ على مظهر الشخصية والمواقع والألوان في كل المشاهد."
  ].join("\n");

  const response = await fetch(baseUrl + "/v1/chat/completions", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "Authorization": "Bearer " + env.OMNIROUTE_API_KEY,
      "Idempotency-Key": "fmstar-plan-" + crypto.randomUUID()
    },
    body: JSON.stringify({
      model: "auto",
      messages: [
        { role: "system", content: systemPrompt },
        { role: "user", content: JSON.stringify(brief) }
      ],
      temperature: 0.7
    })
  });

  if (!response.ok) {
    const status = response.status;
    const error = await response.text();
    const failure = classifyProviderFailure(status);
    const err = new Error("OmniRoute " + status + ": " + error.slice(0, 500));
    err.code = failure;
    err.status = status;
    throw err;
  }

  const payload = await response.json();
  const content = payload?.choices?.[0]?.message?.content;
  const plan = parseModelJson(content);
  const id = crypto.randomUUID();
  const createdAt = new Date().toISOString();
  const manifest = {
    id,
    owner_id: ownerId,
    status: "planned",
    created_at: createdAt,
    updated_at: createdAt,
    brief,
    plan,
    stages: buildStageManifest(),
    memory_key: "fmstar:creative-memory:" + id,
    routing: {
      gateway: "OmniRoute",
      model: response.headers.get("X-OmniRoute-Model") || payload?.model || "auto",
      provider: response.headers.get("X-OmniRoute-Provider") || null,
      decision: response.headers.get("X-OmniRoute-Decision") || null,
      request_id: response.headers.get("X-OmniRoute-Request-Id") || null,
      latency_ms: Number(response.headers.get("X-OmniRoute-Latency-Ms")) || null
    },
    cost: {
      estimated_usd: Number(response.headers.get("X-OmniRoute-Response-Cost")) || null,
      source: "OmniRoute telemetry",
      note: "A zero or missing estimate is not proof of free usage; upstream OmniRoute budgets and provider quotas remain authoritative."
    },
    budget_policy: {
      mode: "omniroute_managed",
      per_video_approval_required: false,
      paid_route_selection_by_fmstar: false,
      provider_quota_enforcement: "delegated_to_omniroute"
    },
    validation: {
      plan_schema: "passed",
      media_artifacts: "not_generated"
    }
  };

  const ttl = 60 * 60 * 24 * 30;
  await env.FMSTAR_KV.put("fmstar:studio-plan:" + id, JSON.stringify(manifest), { expirationTtl: ttl });
  await env.FMSTAR_KV.put(manifest.memory_key, JSON.stringify({
    created_at: createdAt,
    creative_bible: plan.creative_bible,
    title: plan.title,
    genre: plan.genre,
    continuity_rules: plan.creative_bible.continuity_rules || []
  }), { expirationTtl: ttl });

  return manifest;
}
