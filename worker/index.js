/**
 * FMStar Cloudflare Worker
 * File: worker/index.js
 * Bindings: SUPABASE_SERVICE_KEY, GEMINI_API_KEY, ANTHROPIC_API_KEY, HF_TOKEN
 * Variables: SUPABASE_URL, HF_SPACE_URL, VIBEVOICE_SPACE_URL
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

function errorResponse(message, status = 500, extra = {}) {
  return json({ ok: false, error: message, ...extra }, status);
}

function normalizeUrl(value) {
  if (!value || typeof value !== "string") return "";
  return value.trim().replace(/\/+$/, "");
}

function getSupabaseHeaders(env, prefer = "return=representation") {
  if (!env.SUPABASE_SERVICE_KEY) {
    throw new Error("SUPABASE_SERVICE_KEY is not configured");
  }
  return {
    apikey: env.SUPABASE_SERVICE_KEY,
    Authorization: "Bearer " + env.SUPABASE_SERVICE_KEY,
    "Content-Type": "application/json",
    Accept: "application/json",
    Prefer: prefer
  };
}

async function supabaseRequest(env, path, options = {}) {
  const baseUrl = normalizeUrl(env.SUPABASE_URL);
  if (!baseUrl) throw new Error("SUPABASE_URL is not configured");

  const response = await fetch(baseUrl + "/rest/v1/" + path.replace(/^\/+/, ""), {
    ...options,
    headers: {
      ...getSupabaseHeaders(env, options.prefer || "return=representation"),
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

/* KV rate limit: 10 requests per IP per UTC minute. */
async function checkRateLimit(request, env) {
  if (!env.FMSTAR_KV) throw new Error("FMSTAR_KV binding is not configured");

  const forwarded = request.headers.get("CF-Connecting-IP") ||
    request.headers.get("X-Forwarded-For") || "unknown";
  const ip = forwarded.split(",")[0].trim() || "unknown";
  const minute = Math.floor(Date.now() / 60000);
  const key = "rate:" + ip + ":" + minute;
  const current = Number(await env.FMSTAR_KV.get(key) || "0");

  if (current >= 10) {
    return { allowed: false, remaining: 0, reset: (minute + 1) * 60 };
  }
  await env.FMSTAR_KV.put(key, String(current + 1), { expirationTtl: 120 });
  return {
    allowed: true,
    remaining: Math.max(0, 9 - current),
    reset: (minute + 1) * 60
  };
}

function buildGeminiPrompt(input, tool) {
  const dialect = String(input.dialect || "العربية الفصحى").trim();
  const verses = Math.min(40, Math.max(4, Number(input.verses) || 12));
  const prompt = String(input.prompt || "").trim();
  const taskName = tool === "song" ? "كلمات أغنية" : "قصيدة شعرية";

  return [
    "أنت شاعر وكاتب عربي محترف.",
    "اكتب " + taskName + " أصلية باللغة/اللهجة التالية: " + dialect + ".",
    "الفكرة والموضوع: " + prompt,
    "المطلوب: قرابة " + verses + " بيتاً أو سطراً شعرياً مناسباً.",
    "حافظ على قافية موحدة وواضحة قدر الإمكان من البداية إلى النهاية.",
    "اجعل اللغة طبيعية وسلسة ومتوافقة مع اللهجة المطلوبة، وتجنب الحشو والتكرار.",
    "نظّم النص إلى مقاطع واضحة، ويمكن إضافة لازمة متكررة مناسبة للأغنية.",
    "أخرج النص الإبداعي فقط دون شرح أو مقدمات."
  ].join("\n");
}

async function callGemini(env, prompt) {
  if (!env.GEMINI_API_KEY) throw new Error("GEMINI_API_KEY is not configured");

  const endpoint =
    "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent";

  const requestBody = {
    contents: [
      {
        role: "user",
        parts: [{ text: String(prompt || "") }]
      }
    ],
    generationConfig: {
      temperature: 0.85,
      topP: 0.95,
      maxOutputTokens: 4096
    }
  };

  const response = await fetch(endpoint, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "x-goog-api-key": env.GEMINI_API_KEY
    },
    body: JSON.stringify(requestBody)
  });

  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message = payload.error && payload.error.message
      ? payload.error.message
      : "Gemini HTTP " + response.status;
    throw new Error(message);
  }

  const parts = payload.candidates &&
    payload.candidates[0] &&
    payload.candidates[0].content &&
    Array.isArray(payload.candidates[0].content.parts)
    ? payload.candidates[0].content.parts
    : [];
  const result = parts.map((part) => part.text || "").join("").trim();
  if (!result) throw new Error("Gemini returned an empty response");
  return result;
}

async function callClaude(env, prompt) {
  if (!env.ANTHROPIC_API_KEY) throw new Error("ANTHROPIC_API_KEY is not configured");

  const response = await fetch("https://api.anthropic.com/v1/messages", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "x-api-key": env.ANTHROPIC_API_KEY,
      "anthropic-version": "2023-06-01"
    },
    body: JSON.stringify({
      model: "claude-sonnet-4-5",
      max_tokens: 4096,
      messages: [{ role: "user", content: String(prompt || "") }]
    })
  });

  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message = payload.error && payload.error.message
      ? payload.error.message
      : "Claude HTTP " + response.status;
    throw new Error(message);
  }

  const result = Array.isArray(payload.content)
    ? payload.content.filter((part) => part.type === "text")
        .map((part) => part.text || "").join("\n").trim()
    : "";
  if (!result) throw new Error("Claude returned an empty response");
  return result;
}

function isPlaceholderUrl(value) {
  const url = normalizeUrl(value);
  return !url || /placeholder|your[-_ ]?space|example\.com/i.test(url);
}

async function callVideoSpace(env, input) {
  const baseUrl = normalizeUrl(env.HF_SPACE_URL);
  if (isPlaceholderUrl(baseUrl)) {
    throw new Error("HF_SPACE_URL is still a placeholder; configure the real video Space URL");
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
    throw new Error("Video Space HTTP " + response.status + ": " +
      (payload.error || payload.message || response.statusText));
  }
  const videoUrl = payload.video_url || payload.url ||
    (payload.data && (payload.data.video_url || payload.data.url));
  if (!videoUrl || typeof videoUrl !== "string") {
    throw new Error("Video Space response did not contain video_url");
  }
  return {
    video_url: videoUrl,
    provider_event_id: payload.event_id || payload.id || null,
    image_url: payload.image_url || input.image_url || null
  };
}

async function callVibeVoice(env, input) {
  const baseUrl = normalizeUrl(env.VIBEVOICE_SPACE_URL);
  if (isPlaceholderUrl(baseUrl)) {
    throw new Error("VIBEVOICE_SPACE_URL is still a placeholder; configure the real audio Space URL");
  }

  const response = await fetch(baseUrl + "/api/generate", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(env.HF_TOKEN ? { Authorization: "Bearer " + env.HF_TOKEN } : {})
    },
    body: JSON.stringify({
      text: String(input.text || ""),
      prompt: String(input.prompt || ""),
      dialect: input.dialect || null,
      task_id: input.task_id || null
    })
  });

  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error("VibeVoice HTTP " + response.status + ": " +
      (payload.error || payload.message || response.statusText));
  }
  const audioUrl = payload.audio_url || payload.url ||
    (payload.data && (payload.data.audio_url || payload.data.url));
  if (!audioUrl || typeof audioUrl !== "string") {
    throw new Error("VibeVoice response did not contain audio_url");
  }
  return {
    audio_url: audioUrl,
    provider_event_id: payload.event_id || payload.id || null
  };
}

function resolveTool(value) {
  const tool = String(value || "auto").trim().toLowerCase();
  if (["poetry", "poem", "قصيدة", "شعر", "قصيده"].includes(tool)) return "poetry";
  if (["song", "أغنية", "اغنية", "غناء"].includes(tool)) return "song";
  if (["video", "فيديو", "مقطع"].includes(tool)) return "video";
  if (["text", "نص", "كتابة"].includes(tool)) return "text";
  return "auto";
}

function chooseAutoTool(prompt) {
  const value = String(prompt || "").toLowerCase();
  if (/(فيديو|video|مشهد متحرك|لقطة سينمائية|أنشئ مقطع)/i.test(value)) return "video";
  if (/(أغنية|اغنيه|song|غن[ّي]|لحن|موسيقى)/i.test(value)) return "song";
  if (/(قصيدة|شعر|poem|أبيات|قافية)/i.test(value)) return "poetry";
  return "text";
}

async function createTask(env, input) {
  const requestedTool = resolveTool(input.tool || input.mode || "auto");
  const tool = requestedTool === "auto"
    ? chooseAutoTool(input.prompt)
    : requestedTool;

  const row = {
    status: "pending",
    tool,
    mode: input.mode || tool,
    prompt: String(input.prompt || "").trim(),
    dialect: input.dialect || null,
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

/* Compatibility shim: map legacy result_text into the real claude_preview column. */
async function updateTask(env, taskId, updates) {
  const patch = { ...(updates || {}) };
  if (Object.prototype.hasOwnProperty.call(patch, "result_text")) {
    if (!Object.prototype.hasOwnProperty.call(patch, "claude_preview")) {
      patch.claude_preview = patch.result_text;
    }
    delete patch.result_text;
  }
  patch.updated_at = new Date().toISOString();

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
  const taskId = task.id;
  const tool = resolveTool(task.tool);

  try {
    await updateTask(env, taskId, { status: "processing", error_message: null });

    if (tool === "poetry" || tool === "song") {
      const generatedText = await callGemini(
        env,
        buildGeminiPrompt(
          { prompt: task.prompt, dialect: task.dialect },
          tool
        )
      );

      if (tool === "song") {
        const audio = await callVibeVoice(env, {
          text: generatedText,
          prompt: task.prompt,
          dialect: task.dialect,
          task_id: taskId
        });
        await updateTask(env, taskId, {
          status: "done",
          claude_preview: generatedText,
          audio_url: audio.audio_url,
          provider_event_id: audio.provider_event_id
        });
      } else {
        await updateTask(env, taskId, {
          status: "done",
          claude_preview: generatedText
        });
      }
      return;
    }

    if (tool === "video") {
      const video = await callVideoSpace(env, {
        prompt: task.prompt,
        image_url: task.image_url || null,
        mode: task.mode || "video",
        task_id: taskId
      });
      await updateTask(env, taskId, {
        status: "done",
        video_url: video.video_url,
        image_url: video.image_url,
        provider_event_id: video.provider_event_id
      });
      return;
    }

    const generatedText = await callClaude(env, task.prompt);
    await updateTask(env, taskId, {
      status: "done",
      claude_preview: generatedText
    });
  } catch (error) {
    try {
      await updateTask(env, taskId, {
        status: "failed",
        error_message: String(error && error.message ? error.message : error)
      });
    } catch {
      /* Keep the original task/provider error. */
    }
  }
}

async function handleGenerate(request, env, ctx) {
  if (request.method !== "POST") {
    return errorResponse("Method not allowed", 405, { allow: "POST" });
  }

  let limit;
  try {
    limit = await checkRateLimit(request, env);
  } catch (error) {
    return errorResponse(error.message || "Rate limiter unavailable", 503);
  }
  if (!limit.allowed) {
    return json(
      { ok: false, error: "Rate limit exceeded", retry_after: limit.reset },
      429,
      { "Retry-After": String(Math.max(1, limit.reset - Math.floor(Date.now() / 1000))) }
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
      { method: "GET", prefer: "return=representation" }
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

async function handleHealth(env) {
  return json({
    ok: true,
    service: "FMStar Cloudflare Worker",
    configured: {
      supabase: Boolean(env.SUPABASE_URL && env.SUPABASE_SERVICE_KEY),
      gemini: Boolean(env.GEMINI_API_KEY),
      claude: Boolean(env.ANTHROPIC_API_KEY),
      hf_video: Boolean(env.HF_SPACE_URL && !isPlaceholderUrl(env.HF_SPACE_URL)),
      vibevoice: Boolean(env.VIBEVOICE_SPACE_URL && !isPlaceholderUrl(env.VIBEVOICE_SPACE_URL)),
      kv: Boolean(env.FMSTAR_KV)
    },
    timestamp: new Date().toISOString()
  });
}

async function handleBridgeRun(request, env, ctx) {
  return handleGenerate(request, env, ctx);
}

function withCors(response) {
  const headers = new Headers(response.headers);
  for (const [key, value] of Object.entries(CORS_HEADERS)) {
    headers.set(key, value);
  }
  return new Response(response.body, {
    status: response.status,
    statusText: response.statusText,
    headers
  });
}

export default {
  async fetch(request, env, ctx) {
    const origin = request.headers.get("Origin");
    if (origin && origin !== ALLOWED_ORIGIN) {
      return errorResponse("Origin not allowed", 403);
    }

    if (request.method === "OPTIONS") {
      if (origin !== ALLOWED_ORIGIN) return new Response(null, { status: 204 });
      return new Response(null, { status: 204, headers: CORS_HEADERS });
    }

    const url = new URL(request.url);
    const path = url.pathname.replace(/\/+$/, "") || "/";

    try {
      if (path === "/health" && request.method === "GET") {
        return withCors(await handleHealth(env));
      }

      if (
        (path === "/api/v1/studio/generate" || path === "/api/generate") &&
        request.method === "POST"
      ) {
        return withCors(await handleGenerate(request, env, ctx));
      }

      const taskMatch = path.match(/^\/api\/v1\/tasks\/([^/]+)$/);
      if (taskMatch && request.method === "GET") {
        return withCors(await handleTaskStatus(decodeURIComponent(taskMatch[1]), env));
      }

      if (path === "/api/v1/bridge/run" && request.method === "POST") {
        return withCors(await handleBridgeRun(request, env, ctx));
      }

      return errorResponse("Not found", 404);
    } catch (error) {
      return errorResponse(error.message || "Internal server error", 500);
    }
  }
};
