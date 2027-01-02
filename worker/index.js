import { createStudioPlan } from "./studio-orchestrator.js";
import { generateMedia } from "./media-orchestrator.js";

/**
 * FMStar Worker — clean implementation
 * Required secrets: SUPABASE_SERVICE_KEY, OMNIROUTE_API_KEY
 * Variables: SUPABASE_URL, OMNIROUTE_URL, HF_SPACE_URL
 * KV binding: FMSTAR_KV
 */
const ALLOWED_ORIGIN = "https://fefeana.github.io";

const CORS_HEADERS = {
  "Access-Control-Allow-Origin": ALLOWED_ORIGIN,
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type, Authorization",
  "Access-Control-Max-Age": "86400",
  "Vary": "Origin"
};

const JSON_HEADERS = {
  "Content-Type": "application/json; charset=utf-8",
  "Cache-Control": "no-store"
};

function json(data, status = 200, extraHeaders = {}) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { ...CORS_HEADERS, ...JSON_HEADERS, ...extraHeaders }
  });
}

function errorResponse(message, status = 500) {
  return json({ ok: false, error: message }, status);
}

function cleanUrl(value) {
  return typeof value === "string" ? value.trim().replace(/\/+$/, "") : "";
}

function supabaseHeaders(env, prefer = "return=representation") {
  if (!env.SUPABASE_SERVICE_KEY) {
    throw new Error("SUPABASE_SERVICE_KEY is not configured");
  }
  const apiKey = String(env.SUPABASE_SERVICE_KEY).trim();
  const headers = {
    apikey: apiKey,
    "Content-Type": "application/json",
    Accept: "application/json",
    Prefer: prefer
  };

  // New Supabase sb_secret_* keys are opaque API keys, not JWTs.
  // Send them only via apikey; Authorization: Bearer is for JWTs.
  // Keep the Bearer header for legacy service_role JWT keys.
  if (!apiKey.startsWith("sb_secret_")) {
    headers.Authorization = "Bearer " + apiKey;
  }

  return headers;
}

async function supabaseRequest(env, path, options = {}) {
  const baseUrl = cleanUrl(env.SUPABASE_URL);
  if (!baseUrl) throw new Error("SUPABASE_URL is not configured");

  const response = await fetch(baseUrl + "/rest/v1/" + path.replace(/^\/+/, ""), {
    ...options,
    headers: {
      ...supabaseHeaders(env, options.prefer || "return=representation"),
      ...(options.headers || {})
    }
  });

  const raw = await response.text();
  let data = null;
  if (raw) {
    try {
      data = JSON.parse(raw);
    } catch {
      data = raw;
    }
  }

  if (!response.ok) {
    const detail = data && typeof data === "object"
      ? (data.message || data.error || JSON.stringify(data))
      : String(data || response.statusText);
    throw new Error("Supabase HTTP " + response.status + ": " + detail);
  }
  return data;
}

async function checkRateLimit(request, env) {
  if (!env.FMSTAR_KV) throw new Error("FMSTAR_KV binding is not configured");

  const forwarded = request.headers.get("CF-Connecting-IP") ||
    request.headers.get("X-Forwarded-For") || "unknown";
  const ip = forwarded.split(",")[0].trim() || "unknown";
  const minute = Math.floor(Date.now() / 60000);
  const key = "rate:" + ip + ":" + minute;
  const count = Number(await env.FMSTAR_KV.get(key) || "0");

  if (count >= 10) {
    return { allowed: false, reset: (minute + 1) * 60 };
  }

  await env.FMSTAR_KV.put(key, String(count + 1), { expirationTtl: 120 });
  return { allowed: true, remaining: 9 - count, reset: (minute + 1) * 60 };
}

function normalizeTool(value) {
  const tool = String(value || "auto").trim().toLowerCase();
  if (["poetry", "poem", "قصيدة", "شعر", "قصيده"].includes(tool)) return "poetry";
  if (["song", "أغنية", "اغنية", "غناء"].includes(tool)) return "song";
  if (["video", "فيديو", "مقطع"].includes(tool)) return "video";
  if (["text", "نص", "كتابة"].includes(tool)) return "text";
  return "auto";
}

function inferTool(prompt) {
  const value = String(prompt || "").toLowerCase();
  if (/(فيديو|video|مشهد متحرك|لقطة سينمائية|أنشئ مقطع)/i.test(value)) return "video";
  if (/(أغنية|اغنيه|song|غن[ّي]|لحن|موسيقى)/i.test(value)) return "song";
  if (/(قصيدة|شعر|poem|أبيات|قافية)/i.test(value)) return "poetry";
  return "text";
}

function buildPromptFor(input) {
  const prompt = String(input.prompt || "").trim();
  const tool = normalizeTool(input.tool || input.mode);
  const dialect = String(input.dialect || "العربية الفصحى").trim();
  const verses = Math.min(40, Math.max(4, Number(input.verses) || 12));

  if (tool === "poetry") {
    return [
      "أنت شاعر عربي محترف. اكتب قصيدة أصلية باللغة أو اللهجة التالية: " + dialect + ".",
      "الفكرة: " + prompt,
      "اكتب قرابة " + verses + " بيتاً، بقافية موحدة أو متناسقة بوضوح، وصور شعرية طبيعية.",
      "التزم باللهجة المطلوبة دون خلط غير مقصود مع الفصحى.",
      "أخرج القصيدة فقط دون مقدمات أو شرح."
    ].join("\n");
  }

  return [
    "أنت كاتب أغانٍ عربي محترف. اكتب كلمات أغنية أصلية باللغة أو اللهجة التالية: " + dialect + ".",
    "الفكرة: " + prompt,
    "أنشئ مقاطع غنائية واضحة ولازمة (كورس) قابلة للترديد، مع قافية وإيقاع لغوي طبيعيين.",
    "التزم باللهجة المطلوبة.",
    "أخرج كلمات الأغنية فقط دون مقدمات أو شرح."
  ].join("\n");
}

async function callOmniRoute(env, payload) {
  const baseUrl = cleanUrl(env.OMNIROUTE_URL);
  if (!baseUrl || baseUrl === "placeholder") {
    throw new Error("OMNIROUTE_URL غير مضبوط");
  }

  const response = await fetch(baseUrl + "/v1/chat/completions", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(env.OMNIROUTE_API_KEY
        ? { "Authorization": "Bearer " + env.OMNIROUTE_API_KEY }
        : {})
    },
    body: JSON.stringify({
      model: "auto",
      messages: [{ role: "user", content: String(payload.prompt || "") }]
    })
  });

  if (!response.ok) {
    const err = await response.text();
    throw new Error("OmniRoute " + response.status + ": " + err);
  }

  const data = await response.json();
  const content = data && data.choices && data.choices[0] &&
    data.choices[0].message && data.choices[0].message.content;
  const result = typeof content === "string" ? content.trim() : "";
  if (!result) throw new Error("OmniRoute لم يرجع نصاً");
  return result;
}

function isPlaceholder(value) {
  const url = cleanUrl(value);
  return !url || /placeholder|your[-_ ]?space|example\\.com/i.test(url);
}

async function callVideoSpace(env, input) {
  const baseUrl = cleanUrl(env.HF_SPACE_URL);
  if (isPlaceholder(baseUrl)) {
    throw new Error("HF_SPACE_URL is a placeholder; configure the real video Space URL");
  }

  const response = await fetch(baseUrl + "/api/generate", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(env.HF_TOKEN ? { Authorization: "Bearer " + env.HF_TOKEN } : {})
    },
    body: JSON.stringify({
      prompt: String(input.prompt || ""),
      image_url: input.image_url || null,
      mode: input.mode || "video",
      task_id: input.task_id || null
    })
  });

  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(
      "HF Space HTTP " + response.status + ": " +
      (payload.error || payload.message || response.statusText)
    );
  }

  const videoUrl = payload.video_url || payload.url ||
    (payload.data && (payload.data.video_url || payload.data.url));
  if (typeof videoUrl !== "string" || !videoUrl.trim()) {
    throw new Error("HF Space response did not contain video_url");
  }

  return {
    video_url: videoUrl,
    image_url: payload.image_url || input.image_url || null,
    provider_event_id: payload.event_id || payload.id || null
  };
}

async function createTask(env, input) {
  const requested = normalizeTool(input.tool || input.mode);
  const tool = requested === "auto" ? inferTool(input.prompt) : requested;
  const row = {
    status: "pending",
    tool,
    mode: input.mode || tool,
    prompt: String(input.prompt || "").trim(),
    dialect: input.dialect || null,
    verses: input.verses || null,
    image_url: input.image_url || null,
    provider: "fmstar_worker"
  };

  const inserted = await supabaseRequest(env, "fmstar_tasks", {
    method: "POST",
    body: JSON.stringify(row)
  });
  const task = Array.isArray(inserted) ? inserted[0] : inserted;
  if (!task || !task.id) throw new Error("Supabase did not return the created task id");
  return task;
}

async function updateTask(env, taskId, updates) {
  const patch = { ...updates, updated_at: new Date().toISOString() };
  const rows = await supabaseRequest(
    env,
    "fmstar_tasks?id=eq." + encodeURIComponent(taskId),
    {
      method: "PATCH",
      headers: { Prefer: "return=representation" },
      body: JSON.stringify(patch)
    }
  );
  return Array.isArray(rows) ? rows[0] : rows;
}

async function processTask(env, task) {
  try {
    await updateTask(env, task.id, {
      status: "processing",
      error_message: null
    });

    if (task.tool === "video") {
      const video = await callVideoSpace(env, {
        prompt: task.prompt,
        image_url: task.image_url,
        mode: task.mode,
        task_id: task.id
      });
      await updateTask(env, task.id, {
        status: "done",
        video_url: video.video_url,
        image_url: video.image_url,
        provider_event_id: video.provider_event_id
      });
      return;
    }

    if (!["poetry", "text", "song"].includes(task.tool)) {
      throw new Error("Unsupported tool: " + task.tool);
    }

    const prompt = task.tool === "text"
      ? String(task.prompt || "")
      : buildPromptFor(task);
    const generatedText = await callOmniRoute(env, { prompt });
    await updateTask(env, task.id, {
      status: "done",
      claude_preview: generatedText
    });
  } catch (error) {
    try {
      await updateTask(env, task.id, {
        status: "failed",
        error_message: String(error && error.message ? error.message : error)
      });
    } catch {
      // Preserve the original processing error.
    }
  }
}

async function handleGenerate(request, env, ctx) {
  if (request.method !== "POST") {
    return errorResponse("Method not allowed", 405);
  }

  let limit;
  try {
    limit = await checkRateLimit(request, env);
  } catch (error) {
    return errorResponse(error.message || "Rate limiter unavailable", 503);
  }

  if (!limit.allowed) {
    const retryAfter = Math.max(1, limit.reset - Math.floor(Date.now() / 1000));
    return json(
      { ok: false, error: "Rate limit exceeded", retry_after: limit.reset },
      429,
      { "Retry-After": String(retryAfter) }
    );
  }

  let input;
  try {
    input = await request.json();
  } catch {
    return errorResponse("Request body must be valid JSON", 400);
  }

  if (!input || typeof input.prompt !== "string" || !input.prompt.trim()) {
    return errorResponse("prompt is required", 400);
  }
  if (input.prompt.length > 12000) {
    return errorResponse("prompt is too long (maximum 12000 characters)", 400);
  }

  try {
    const task = await createTask(env, input);
    if (!ctx || typeof ctx.waitUntil !== "function") {
      return errorResponse("Worker execution context is unavailable", 500);
    }

    ctx.waitUntil(processTask(env, task));
    return json({
      ok: true,
      task_id: task.id,
      status: task.status || "pending",
      tool: task.tool,
      message: "Task accepted"
    }, 202);
  } catch (error) {
    return errorResponse(error.message || "Could not create task", 500);
  }
}

async function handleTaskStatus(taskId, env) {
  if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(taskId)) {
    return errorResponse("Invalid task id", 400);
  }

  try {
    const rows = await supabaseRequest(
      env,
      "fmstar_tasks?id=eq." + encodeURIComponent(taskId) +
        "&select=id,status,tool,prompt,video_url,audio_url,image_url,claude_preview,error_message,created_at,updated_at",
      { method: "GET" }
    );
    const task = Array.isArray(rows) ? rows[0] : null;
    if (!task) return errorResponse("Task not found", 404);

    const preview = task.claude_preview || null;
    return json({
      ok: true,
      task_id: task.id,
      status: task.status,
      video_url: task.video_url || null,
      audio_url: task.audio_url || null,
      image_url: task.image_url || null,
      preview,
      result: preview,
      lyrics: task.tool === "song" ? preview : null,
      degraded: false,
      error: task.error_message || null
    });
  } catch (error) {
    return errorResponse(error.message || "Could not read task", 500);
  }
}


async function verifyStudioUser(request, env) {
  const authorization = request.headers.get("Authorization") || "";
  const match = authorization.match(/^Bearer\s+(.+)$/i);
  if (!match) return { ok: false, status: 401, error: "Sign in to FMStar before using paid studio generation." };
  const baseUrl = cleanUrl(env.SUPABASE_URL);
  const publishableKey = String(env.SUPABASE_PUBLISHABLE_KEY || "").trim();
  if (!baseUrl || !publishableKey) {
    return { ok: false, status: 503, error: "Supabase Auth is not configured on this Worker." };
  }
  try {
    const response = await fetch(baseUrl + "/auth/v1/user", {
      method: "GET",
      headers: {
        apikey: publishableKey,
        Authorization: "Bearer " + match[1]
      }
    });
    if (!response.ok) return { ok: false, status: 401, error: "Your FMStar session is invalid or expired. Sign in again." };
    const user = await response.json();
    if (!user || typeof user.id !== "string") {
      return { ok: false, status: 401, error: "Supabase Auth did not return a verified user." };
    }
    if (user.is_anonymous === true) {
      return { ok: false, status: 403, error: "Anonymous sessions cannot use paid studio generation." };
    }
    return { ok: true, userId: user.id };
  } catch {
    return { ok: false, status: 503, error: "Could not verify your FMStar session with Supabase Auth." };
  }
}

async function handleStudioPlan(request, env) {
  if (request.method !== "POST") return errorResponse("Method not allowed", 405);
  const auth = await verifyStudioUser(request, env);
  if (!auth.ok) return errorResponse(auth.error, auth.status);
  let limit;
  try {
    limit = await checkRateLimit(request, env);
  } catch (error) {
    return errorResponse(error.message || "Rate limiter unavailable", 503);
  }
  if (!limit.allowed) {
    return json({ ok: false, error: "Rate limit exceeded", retry_after: limit.reset }, 429);
  }
  let input;
  try {
    input = await request.json();
  } catch {
    return errorResponse("Request body must be valid JSON", 400);
  }
  if (!input || typeof input.prompt !== "string" || !input.prompt.trim()) {
    return errorResponse("prompt is required", 400);
  }
  if (input.prompt.length > 6000) return errorResponse("prompt is too long", 413);
  try {
    const plan = await createStudioPlan(env, input, auth.userId);
    return json({ ok: true, plan }, 201);
  } catch (error) {
    const status = Number(error.status) || 502;
    const code = error.code || "studio_plan_failed";
    const safeMessage = code === "budget_blocked"
      ? "OmniRoute blocked this request because its configured budget was reached."
      : code === "quota_blocked"
        ? "OmniRoute reports that the available provider quota is exhausted."
        : code === "provider_auth_blocked"
          ? "OmniRoute provider authentication needs attention."
          : String(error.message || "Studio planning failed").slice(0, 300);
    return json({ ok: false, code, error: safeMessage }, status >= 400 && status < 600 ? status : 502);
  }
}

async function handleStudioCapabilities(env) {
  const baseUrl = cleanUrl(env.OMNIROUTE_URL);
  if (!baseUrl || !env.OMNIROUTE_API_KEY) {
    return errorResponse("OmniRoute is not configured", 503);
  }
  try {
    const headers = { Authorization: "Bearer " + env.OMNIROUTE_API_KEY };
    const [modelsResponse, musicResponse, videoResponse] = await Promise.all([
      fetch(baseUrl + "/v1/models", { headers }),
      fetch(baseUrl + "/v1/music/generations", { headers }),
      fetch(baseUrl + "/v1/videos/generations", { headers })
    ]);
    const failed = [modelsResponse, musicResponse, videoResponse].find((response) => !response.ok);
    if (failed) {
      return json({
        ok: false,
        error: "OmniRoute model catalog unavailable",
        upstream_status: failed.status
      }, failed.status === 429 ? 429 : 502);
    }
    const [modelsPayload, musicPayload, videoPayload] = await Promise.all([
      modelsResponse.json(), musicResponse.json(), videoResponse.json()
    ]);
    const models = Array.isArray(modelsPayload.data) ? modelsPayload.data : [];
    const musicModels = Array.isArray(musicPayload.data) ? musicPayload.data : [];
    const videoModels = Array.isArray(videoPayload.data) ? videoPayload.data : [];
    return json({
      ok: true,
      gateway: "OmniRoute",
      model_catalog: {
        reachable: true,
        count: models.length,
        models: models.slice(0, 200).map((model) => ({
          id: model.id || null,
          name: model.name || model.id || null,
          owned_by: model.owned_by || null
        }))
      },
      media_catalogs: {
        music: musicModels.map((model) => ({ id: model.id, name: model.name || model.id, owned_by: model.owned_by || null })),
        video: videoModels.map((model) => ({ id: model.id, name: model.name || model.id, owned_by: model.owned_by || null }))
      },
      configured_routes: {
        music_model: env.OMNIROUTE_MUSIC_MODEL || null,
        music_model_available: musicModels.some((model) => model.id === env.OMNIROUTE_MUSIC_MODEL),
        video_model: env.OMNIROUTE_VIDEO_MODEL || null,
        video_model_available: videoModels.some((model) => model.id === env.OMNIROUTE_VIDEO_MODEL)
      },
      routing_policy: {
        provider_selection: "delegated_to_omniroute",
        quota_and_budget_enforcement: "delegated_to_omniroute",
        per_video_approval_required: false,
        note: "Specialty catalogs list enabled model routes; remaining quota and budget are enforced at request time by OmniRoute."
      }
    });
  } catch {
    return errorResponse("Could not reach OmniRoute model catalogs", 503);
  }
}

async function handleStudioMedia(request, env, kind) {
  if (request.method !== "POST") return errorResponse("Method not allowed", 405);
  const auth = await verifyStudioUser(request, env);
  if (!auth.ok) return errorResponse(auth.error, auth.status);
  let limit;
  try {
    limit = await checkRateLimit(request, env);
  } catch (error) {
    return errorResponse(error.message || "Rate limiter unavailable", 503);
  }
  if (!limit.allowed) {
    return json({ ok: false, error: "Rate limit exceeded", retry_after: limit.reset }, 429);
  }

  let input;
  try {
    input = await request.json();
  } catch {
    return errorResponse("Request body must be valid JSON", 400);
  }
  if (!input || typeof input.prompt !== "string" || !input.prompt.trim()) {
    return errorResponse("prompt is required", 400);
  }
  if (input.prompt.length > 6000) return errorResponse("prompt is too long", 413);
  if (input.image_url && (typeof input.image_url !== "string" || !/^https:\/\//i.test(input.image_url))) {
    return errorResponse("image_url must be an HTTPS URL", 400);
  }

  try {
    const job = await generateMedia(env, input, kind);
    if (env.FMSTAR_KV) {
      const stored = { ...job, owner_id: auth.userId, artifact: job.artifact && job.artifact.b64_json ? {
        mime_type: job.artifact.mime_type,
        format: job.artifact.format,
        source: job.artifact.source,
        delivery: "base64_returned_once"
      } : job.artifact };
      try {
        await env.FMSTAR_KV.put("fmstar:media-job:" + job.id, JSON.stringify(stored), { expirationTtl: 60 * 60 * 24 * 7 });
      } catch {
        // Upstream generation may already have incurred cost; avoid a retry-looking 5xx.
        job.persistence_warning = "Media was returned, but job metadata could not be persisted.";
      }
    }
    return json({
      ok: true,
      job,
      message: job.state === "provider_pending"
        ? "تم قبول الطلب لدى المزود؛ لم يصل الملف النهائي بعد."
        : "أعاد OmniRoute مخرجاً إعلامياً. لم يتم بعد تجميعه في فيلم MP4 نهائي."
    }, job.state === "provider_pending" ? 202 : 200);
  } catch (error) {
    const status = Number(error.status) || 502;
    const code = error.code || "media_generation_failed";
    const safeMessage = code === "budget_blocked"
      ? "OmniRoute أوقف الطلب لأن الميزانية المضبوطة وصلت إلى حدها."
      : code === "quota_blocked"
        ? "حصة المزود في OmniRoute غير متاحة حالياً."
        : code === "provider_auth_blocked"
          ? "مصادقة المزود داخل OmniRoute تحتاج إلى مراجعة."
          : String(error.message || "Media generation failed").slice(0, 300);
    return json({ ok: false, code, error: safeMessage, lyrics: typeof error.lyrics === "string" ? error.lyrics : null }, status >= 400 && status < 600 ? status : 502);
  }
}

async function handleFilmSubmit(request, env) {
  if (request.method !== "POST") return errorResponse("Method not allowed", 405);
  const auth = await verifyStudioUser(request, env);
  if (!auth.ok) return errorResponse(auth.error, auth.status);
  if (!env.FMSTAR_KV) return errorResponse("Studio plan storage is unavailable", 503);
  if (!env.FMSTAR_RENDER_URL || !env.FMSTAR_RENDER_TOKEN) {
    return errorResponse("The film renderer is not configured yet.", 503);
  }
  let limit;
  try { limit = await checkRateLimit(request, env); }
  catch (error) { return errorResponse(error.message || "Rate limiter unavailable", 503); }
  if (!limit.allowed) return json({ ok: false, error: "Rate limit exceeded" }, 429);
  let input;
  try { input = await request.json(); }
  catch { return errorResponse("Request body must be valid JSON", 400); }
  const planId = typeof input?.plan_id === "string" ? input.plan_id.trim() : "";
  if (!planId || planId.length > 100) return errorResponse("plan_id is required", 400);
  const raw = await env.FMSTAR_KV.get("fmstar:studio-plan:" + planId);
  if (!raw) return errorResponse("Studio plan not found or expired", 404);
  const manifest = JSON.parse(raw);
  if (manifest.owner_id !== auth.userId) return errorResponse("Studio plan not found", 404);
  const base = cleanUrl(env.FMSTAR_RENDER_URL);
  try {
    const response = await fetch(base + "/api/v1/studio/render/submit", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-FMStar-Render-Token": env.FMSTAR_RENDER_TOKEN
      },
      body: JSON.stringify({ owner_id: auth.userId, plan: manifest })
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok || !payload.ok || !payload.job?.id) {
      return json({ ok: false, error: payload.error || "Film renderer rejected the job." }, response.status >= 400 ? response.status : 502);
    }
    return json({ ok: true, job: payload.job }, 202);
  } catch (error) {
    return errorResponse("Film renderer is unreachable: " + String(error.message || error).slice(0, 180), 503);
  }
}

async function handleFilmStatus(request, jobId, env) {
  const auth = await verifyStudioUser(request, env);
  if (!auth.ok) return errorResponse(auth.error, auth.status);
  if (env.FMSTAR_RENDER_URL && env.FMSTAR_RENDER_TOKEN) {
    try {
      await fetch(cleanUrl(env.FMSTAR_RENDER_URL) + "/api/v1/studio/render/heartbeat", {
        headers: { "X-FMStar-Render-Token": env.FMSTAR_RENDER_TOKEN }
      });
    } catch { /* Status remains readable from Supabase if the renderer is sleeping. */ }
  }
  try {
    const rows = await supabaseRequest(
      env,
      "fmstar_film_jobs?id=eq." + encodeURIComponent(jobId) +
        "&owner_id=eq." + encodeURIComponent(auth.userId) +
        "&select=id,status,stage,progress,title,scenes,music,cost,artifact,error_message,created_at,updated_at&limit=1",
      { method: "GET", prefer: "return=minimal" }
    );
    const job = Array.isArray(rows) ? rows[0] : null;
    if (!job) return errorResponse("Film job not found", 404);
    return json({ ok: true, job });
  } catch (error) {
    return errorResponse("Could not read film job status: " + String(error.message || error).slice(0, 180), 503);
  }
}

async function handleStudioMediaStatus(request, jobId, env) {
  const auth = await verifyStudioUser(request, env);
  if (!auth.ok) return errorResponse(auth.error, auth.status);
  if (!env.FMSTAR_KV) return errorResponse("Media job storage is unavailable", 503);
  const raw = await env.FMSTAR_KV.get("fmstar:media-job:" + jobId);
  if (!raw) return errorResponse("Media job not found or expired", 404);
  const job = JSON.parse(raw);
  if (job.owner_id !== auth.userId) return errorResponse("Media job not found", 404);
  delete job.owner_id;
  return json({ ok: true, job });
}

async function handleHealth(env) {
  return json({
    ok: true,
    service: "fmstar-worker",
    config: {
      supabase_url: Boolean(env.SUPABASE_URL),
      supabase_key: Boolean(env.SUPABASE_SERVICE_KEY),
      omniroute_url: Boolean(env.OMNIROUTE_URL) && env.OMNIROUTE_URL !== "placeholder",
      omniroute_key: Boolean(env.OMNIROUTE_API_KEY),
      kv: Boolean(env.FMSTAR_KV)
    }
  });
}

async function handleBridgeRun(request, env, ctx) {
  return handleGenerate(request, env, ctx);
}

export default {
  async fetch(request, env, ctx) {
    try {
      const origin = request.headers.get("Origin");
      if (origin && origin !== ALLOWED_ORIGIN) {
        return errorResponse("Origin not allowed", 403);
      }

      if (request.method === "OPTIONS") {
        return new Response(null, {
          status: 204,
          headers: origin === ALLOWED_ORIGIN ? CORS_HEADERS : {}
        });
      }

      const url = new URL(request.url);
      const path = url.pathname.replace(/\/+$/, "") || "/";


      if (path === "/api/v1/studio/films" && request.method === "POST") {
        return await handleFilmSubmit(request, env);
      }

      const filmJobMatch = path.match(/^\/api\/v1\/studio\/films\/([^/]+)$/);
      if (filmJobMatch && request.method === "GET") {
        return await handleFilmStatus(request, decodeURIComponent(filmJobMatch[1]), env);
      }

      if (path === "/api/v1/studio/music" && request.method === "POST") {
        return await handleStudioMedia(request, env, "music");
      }

      if (path === "/api/v1/studio/video" && request.method === "POST") {
        return await handleStudioMedia(request, env, "video");
      }

      const mediaJobMatch = path.match(/^\/api\/v1\/studio\/media\/([^/]+)$/);
      if (mediaJobMatch && request.method === "GET") {
        return await handleStudioMediaStatus(request, decodeURIComponent(mediaJobMatch[1]), env);
      }

      if (path === "/api/v1/studio/capabilities" && request.method === "GET") {
        return await handleStudioCapabilities(env);
      }

      if (path === "/api/v1/studio/plan" && request.method === "POST") {
        return await handleStudioPlan(request, env);
      }

      if (path === "/health" && request.method === "GET") {
        return await handleHealth(env);
      }

      if (
        (path === "/api/v1/studio/generate" || path === "/api/generate") &&
        request.method === "POST"
      ) {
        return await handleGenerate(request, env, ctx);
      }

      const taskMatch = path.match(/^\/api\/v1\/tasks\/([^/]+)$/);
      if (taskMatch && request.method === "GET") {
        return await handleTaskStatus(decodeURIComponent(taskMatch[1]), env);
      }

      if (path === "/api/v1/bridge/run" && request.method === "POST") {
        return await handleBridgeRun(request, env, ctx);
      }

      return errorResponse("Not found", 404);
    } catch (error) {
      const message = error && typeof error.message === "string"
        ? error.message
        : "Internal server error";
      return errorResponse(message, 500);
    }
  }
};
