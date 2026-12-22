import http.server
from pathlib import Path
import socketserver
import json
import os
import subprocess
import time
import urllib.request
import urllib.error
import urllib.parse
import uuid
import zipfile
import io
import threading
import html
import re
import secrets
import sys
import gzip
import hmac
from concurrent.futures import ThreadPoolExecutor

try:
    _FILE_DIR = os.path.dirname(os.path.abspath(__file__))
    _PARENT_DIR = os.path.dirname(_FILE_DIR)
    for _p in (_FILE_DIR, _PARENT_DIR):
        if _p not in sys.path:
            sys.path.insert(0, _p)
    from scripts import ai_bridge as _ai_bridge
except Exception:
    _ai_bridge = None

# --- FMSTAR CORS HELPER ---
ALLOWED_ORIGINS = {
    "https://fefeana.github.io",
    "https://fmstar-ai-studio.onrender.com",
    "https://fmstar-backend-v2.onrender.com",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
}

def resolve_cors_origin(request_origin):
    """Return an explicitly allowed origin; never reflect/fallback for unknown origins."""
    if not request_origin:
        return ""
    cleaned = request_origin.strip().rstrip("/")
    configured = {
        item.strip().rstrip("/")
        for item in os.getenv("ALLOWED_ORIGINS", "").split(",")
        if item.strip()
    }
    single_extra = os.getenv("ALLOWED_ORIGIN", "").strip().rstrip("/")
    if single_extra:
        configured.add(single_extra)
    if cleaned in ALLOWED_ORIGINS or cleaned in configured:
        return cleaned
    # Local development only; never allow arbitrary remote origins.
    parsed = urllib.parse.urlparse(cleaned)
    if parsed.scheme == "http" and parsed.hostname in ("localhost", "127.0.0.1") and parsed.port:
        return cleaned
    return ""
# --- END FMSTAR CORS HELPER ---

_RATE_LIMIT_STORE = {}
_RATE_LIMIT_LOCK = threading.Lock()
_SCRIPT_RE = re.compile(r'(?is)<\s*script[^>]*>.*?<\s*/\s*script\s*>|javascript:|on\w+\s*=')

def sanitize_text_input(val: str) -> str:
    if not isinstance(val, str):
        return ""
    cleaned = _SCRIPT_RE.sub("", val)
    return html.escape(cleaned.strip())

def check_rate_limit(ip: str, limit: int = 10, window_seconds: int = 60) -> bool:
    now = time.time()
    with _RATE_LIMIT_LOCK:
        entry = _RATE_LIMIT_STORE.get(ip)
        if not entry or (now - entry["window_start"]) >= window_seconds:
            _RATE_LIMIT_STORE[ip] = {"count": 1, "window_start": now}
            return True
        entry["count"] += 1
        return entry["count"] <= limit

def generate_shareable_creation(track_title: str, audio_url: str) -> dict:
    """توليد معرف فريد وإنشاء روابط المشاركة للسوشيال ميديا"""
    unique_id = str(uuid.uuid4())[:8]
    share_link = f"https://fmstar.app/s/{unique_id}"
    
    share_text = f"استمع إلى إبداعي الجديد '{track_title}' عبر صوت الأثير في FMStar! 🎧✨\n{share_link}"
    encoded_text = urllib.parse.quote(share_text)
    encoded_url = urllib.parse.quote(share_link)

    social_links = {
        "whatsapp": f"https://api.whatsapp.com/send?text={encoded_text}",
        "x_twitter": f"https://twitter.com/intent/tweet?text={encoded_text}",
        "telegram": f"https://t.me/share/url?url={encoded_url}&text={urllib.parse.quote(track_title)}"
    }

    return {
        "creation_id": unique_id,
        "share_link": share_link,
        "social_links": social_links
    }

PORT = int(os.getenv("PORT", "3000"))
REMOTE_MODEL_URL = os.getenv("REMOTE_MODEL_URL", "https://api.ltx.io/v1/generate")

# --- FMSTAR API V1 GATEWAY ---
FMSTAR_TASKS = {}
_FMSTAR_TASKS_LOCK = threading.Lock()
_MAX_STORED_TASKS = 200

def _store_task(task_id: str, task_data: dict):
    with _FMSTAR_TASKS_LOCK:
        FMSTAR_TASKS[task_id] = task_data
        while len(FMSTAR_TASKS) > _MAX_STORED_TASKS:
            oldest_key = next(iter(FMSTAR_TASKS))
            FMSTAR_TASKS.pop(oldest_key, None)


# Video generation runs off the request thread so browser/proxy timeouts do not
# interrupt long provider jobs. The free Render service has no durable database
# configured, so task state is process-local and explicitly not restart-durable.
_VIDEO_JOB_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="fmstar-video")
_VIDEO_IDEMPOTENCY = {}


def _run_video_generation_job(task_id, prompt, reference_image, duration, aspect_ratio):
    try:
        from scripts.video_generation import VideoGenerationError, submit_image_to_video, submit_text_to_video
        if reference_image:
            media_result = submit_image_to_video(
                prompt=prompt,
                image_data_url=reference_image,
                duration=duration,
                aspect_ratio=aspect_ratio,
            )
        else:
            media_result = submit_text_to_video(
                prompt=prompt,
                duration=duration,
                aspect_ratio=aspect_ratio,
            )
        video_url = media_result.get("video_url")
        if not isinstance(video_url, str) or not video_url.startswith(("https://", "http://")):
            raise VideoGenerationError(
                "video_result_missing",
                "OmniRoot did not return a valid completed video URL.",
                502,
            )
        with _FMSTAR_TASKS_LOCK:
            task = FMSTAR_TASKS.get(task_id)
            if task is not None:
                task.update({
                    "status": "completed",
                    "updated_at": time.time(),
                    "video_url": video_url,
                    "provider": media_result.get("provider"),
                    "model": media_result.get("model"),
                    "cost_usd": media_result.get("cost_usd"),
                    "request_id": media_result.get("request_id"),
                    "generation_mode": "image_to_video" if reference_image else "text_to_video",
                })
    except VideoGenerationError as exc:
        with _FMSTAR_TASKS_LOCK:
            task = FMSTAR_TASKS.get(task_id)
            if task is not None:
                task.update({
                    "status": "failed",
                    "updated_at": time.time(),
                    "error": str(exc),
                    "error_code": exc.code,
                })
    except Exception:
        with _FMSTAR_TASKS_LOCK:
            task = FMSTAR_TASKS.get(task_id)
            if task is not None:
                task.update({
                    "status": "failed",
                    "updated_at": time.time(),
                    "error": "تعذر إكمال توليد الفيديو عبر OmniRoot. راجع سجل الخادم دون إعادة إرسال الطلب تلقائياً.",
                    "error_code": "video_job_failed",
                })

def _build_omniroute_candidates(base_url: str):
    cleaned = (base_url or "").strip().rstrip(" \t\r\n.,;").rstrip("/")
    if not cleaned:
        return []
    if cleaned.endswith("/chat/completions") or "/chat/completions" in cleaned or cleaned.endswith("/responses"):
        return [cleaned]
    candidates = []
    if cleaned.endswith("/v1") or cleaned.endswith("/api/v1"):
        candidates.append(f"{cleaned}/chat/completions")
        root_part = cleaned.rsplit("/v1", 1)[0]
        if root_part:
            candidates.append(f"{root_part}/v1/chat/completions")
    else:
        candidates.append(f"{cleaned}/v1/chat/completions")
        candidates.append(f"{cleaned}/chat/completions")
    seen = []
    for c in candidates:
        if c not in seen:
            seen.append(c)
    return seen

def _omniroute_models_url(base_url: str) -> str:
    """Build the OpenAI-compatible model-list endpoint from a configured gateway URL."""
    cleaned = (base_url or "").strip().rstrip(" \t\r\n.,;").rstrip("/")
    if not cleaned:
        return ""
    for suffix in ("/chat/completions", "/responses"):
        if cleaned.endswith(suffix):
            cleaned = cleaned[:-len(suffix)]
            break
    if cleaned.endswith("/v1") or cleaned.endswith("/api/v1"):
        return cleaned + "/models"
    return cleaned + "/v1/models"


def _omniroute_chat(
    prompt_text,
    system_text="You are FMStar AI Studio creative assistant.",
    agent="auto",
    mode="studio",
):
    if _ai_bridge is not None:
        return _ai_bridge.run_bridge(
            prompt_text=prompt_text,
            agent=agent,
            mode=mode,
            system_text=system_text,
        )

    base_url = (os.getenv("OMNIROOT_BASE_URL") or os.getenv("OMNIROUTE_BASE_URL") or os.getenv("OMNIROUTE_CLOUD_URL") or "").strip().rstrip(" \t\r\n.,;").rstrip("/")
    omni_key = (os.getenv("OMNIROOT_API_KEY") or os.getenv("OMNIROUTE_API_KEY") or "").strip()
    gemini_key = (os.getenv("GEMINI_API_KEY") or os.getenv("GEMINI_KEY-KEY") or "").strip()
    model_name = (os.getenv("OMNIROOT_MODEL") or os.getenv("OMNIROUTE_MODEL") or "gemini-2.5-flash").strip()

    diagnostics = []
    if base_url and omni_key:
        payload = json.dumps({
            "model": model_name,
            "messages": [
                {"role": "system", "content": system_text},
                {"role": "user", "content": prompt_text}
            ]
        }).encode("utf-8")
        candidates = _build_omniroute_candidates(base_url)
        for idx, endpoint in enumerate(candidates):
            req = urllib.request.Request(
                endpoint,
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "User-Agent": "FMStar-Studio/2.0",
                    "Authorization": f"Bearer {omni_key}"
                },
                method="POST"
            )
            try:
                with urllib.request.urlopen(req, timeout=25) as resp:
                    raw = json.loads(resp.read().decode("utf-8", errors="ignore"))
                    choices = raw.get("choices") or []
                    text = ""
                    if choices and isinstance(choices[0], dict):
                        msg = choices[0].get("message") or {}
                        text = msg.get("content") or choices[0].get("text") or ""
                    if not text:
                        text = raw.get("output") or raw.get("optimized_prompt") or raw.get("text") or ""
                    if text:
                        return {"ok": True, "provider": "omniroute", "agent": agent, "model": raw.get("model", model_name), "preview": text}
                    diagnostics.append("OmniRoute returned empty response content")
                    break
            except urllib.error.HTTPError as he:
                parsed_ep = urllib.parse.urlparse(endpoint)
                safe_ep = f"{parsed_ep.scheme}://{parsed_ep.netloc}{parsed_ep.path}"
                diagnostics.append(f"OmniRoute {safe_ep}: HTTP {he.code}")
                if he.code == 404 and idx < len(candidates) - 1:
                    continue
                break
            except Exception as exc:
                diagnostics.append(f"OmniRoute: {exc}")
                break

    if gemini_key:
        gemini_endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={urllib.parse.quote(gemini_key)}"
        g_payload = json.dumps({
            "contents": [{"parts": [{"text": f"{system_text}\n\n{prompt_text}"}]}]
        }).encode("utf-8")
        g_req = urllib.request.Request(
            gemini_endpoint,
            data=g_payload,
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        try:
            with urllib.request.urlopen(g_req, timeout=25) as g_resp:
                g_raw = json.loads(g_resp.read().decode("utf-8", errors="ignore"))
                candidates = g_raw.get("candidates") or []
                if candidates:
                    parts = (candidates[0].get("content") or {}).get("parts") or []
                    if parts and parts[0].get("text"):
                        return {"ok": True, "provider": "gemini-direct", "agent": "gemini", "model": "gemini-2.5-flash", "preview": parts[0]["text"].strip()}
        except Exception as exc:
            diagnostics.append(f"Gemini: {exc}")

    return {
        "ok": True,
        "degraded": True,
        "provider": "studio-local",
        "agent": agent,
        "preview": f"مسودة استوديو FMStar جاهزة للمعاينة:\n{prompt_text}",
        "note": "لم يتوفر مزود توليد حي. اضبط OMNIROOT_BASE_URL وOMNIROOT_API_KEY في بيئة خادم FMStar، أو استخدم أسماء OMNIROUTE القديمة للتوافق.",
        "diagnostics": diagnostics,
    }

def handle_fmstar_v1_post(handler, parsed_path, body_data):
    if parsed_path in ("/api/v1/studio/generate", "/api/v1/bridge/run"):
        raw_prompt = body_data.get("prompt") or body_data.get("text") or body_data.get("topic") or ""
        prompt = sanitize_text_input(str(raw_prompt))[:4000]
        if not prompt:
            return 400, {"ok": False, "error": "prompt is required"}
        agent = sanitize_text_input(str(body_data.get("agent") or "auto")).lower() or "auto"
        mode = sanitize_text_input(str(body_data.get("mode") or body_data.get("tool") or "studio")) or "studio"
        system_prompt = sanitize_text_input(str(body_data.get("system") or ""))[:1000]
        if not system_prompt:
            mode_key = (mode or "").strip().lower()
            if mode_key in ("فيديو", "video", "film", "cinematic"):
                system_prompt = "أنت مخرج ومنتج فيديو محترف في FMStar. حوّل الفكرة إلى حزمة إنتاج فيديو عملية بالعربية: عنوان، ملخص، سيناريو، تقسيم مشاهد مرقم مع المدة، وصف بصري، حركة الكاميرا والشخصيات، الحوار والتعليق الصوتي، الموسيقى والمؤثرات، وموجهات توليد الصور والفيديو لكل مشهد. حافظ على اتساق الشخصيات. لا تدّعِ إنشاء ملف فيديو فعلي؛ أنت تُنتج خطة وسيناريو وموجهات قابلة للإرسال لمحرك فيديو."
            elif mode_key in ("قصيدة", "poetry", "poem"):
                system_prompt = "أنت شاعر عربي محترف. اكتب قصيدة أصلية متماسكة وجميلة وفق الفكرة والنمط واللهجة المطلوبة. تجنب الحشو والتكرار، وقدم عنواناً مناسباً."
            elif mode_key in ("أغنية", "song", "music"):
                system_prompt = "أنت كاتب أغانٍ ومنتج موسيقي. أنشئ كلمات أغنية أصلية منظمة إلى مقاطع ولازمة، ثم أضف وصفاً عملياً للحن والإيقاع والآلات والمزاج والأداء الصوتي. لا تدّعِ إنشاء ملف صوتي فعلي."
            else:
                system_prompt = "أنت مساعد إبداعي في استوديو FMStar. أنشئ مسودة أصلية مفيدة وفق نوع العمل المطلوب."

        reference_image = body_data.get("reference_image") or body_data.get("image")
        mode_key = (mode or "").strip().lower()
        is_image = mode_key in ("صورة", "image", "images", "image-generation")
        if is_image:
            try:
                from scripts.image_generation import ImageGenerationError, submit_text_to_image
                image_result = submit_text_to_image(prompt=prompt)
                image_url = image_result.get("image_url")
                if not image_url:
                    raise ImageGenerationError("invalid_image_response", "OmniRoot returned no generated image URL.", 502)
                return 200, {
                    "ok": True,
                    "degraded": False,
                    "artifact_type": "generated_image",
                    "image_url": image_url,
                    "provider": image_result.get("provider"),
                    "model": image_result.get("model"),
                    "cost_usd": image_result.get("cost_usd"),
                    "preview": image_result.get("note", "اكتمل توليد الصورة عبر OmniRoot.")
                }
            except ImageGenerationError as exc:
                return exc.http_status, {"ok": False, "status": exc.code, "error": str(exc)}
            except Exception:
                return 502, {"ok": False, "status": "image_gateway_error", "error": "تعذر إكمال توليد الصورة عبر OmniRoot."}
        is_song = mode_key in ("أغنية", "song", "music")
        if is_song:
            try:
                from scripts.music_generation import MusicGenerationError, submit_music
                dialect = sanitize_text_input(str(body_data.get("dialect") or "العربية البيضاء"))[:120]
                music_prompt = (
                    "Create a complete original song with a memorable melody and musical arrangement. "
                    "Use vocals and lyrics when requested by the user; otherwise create a polished instrumental. "
                    "Language/dialect: " + dialect + ". Creative brief: " + prompt
                )
                music_result = submit_music(
                    prompt=music_prompt,
                    duration=body_data.get("duration", 30),
                )
                return 200, {
                    "ok": True,
                    "degraded": False,
                    "artifact_type": "generated_music",
                    "provider": music_result.get("provider"),
                    "model": music_result.get("model"),
                    "audio_url": music_result.get("audio_url"),
                    "audio_data_url": music_result.get("audio_data_url"),
                    "audio_format": music_result.get("audio_format"),
                    "cost_usd": music_result.get("cost_usd"),
                    "preview": music_result.get("preview", "اكتمل توليد الأغنية واللحن عبر OmniRoot."),
                }
            except MusicGenerationError as exc:
                return exc.http_status, {"ok": False, "status": exc.code, "error": str(exc)}
            except Exception:
                return 502, {"ok": False, "status": "music_gateway_error", "error": "تعذر إكمال توليد الأغنية عبر OmniRoot."}

        is_video = mode_key in ("فيديو", "video", "film", "cinematic")
        if is_video:
            # The client may send an idempotency key. Replays return the same
            # task and never start a second billable provider request.
            idempotency_key = str(
                handler.headers.get("Idempotency-Key")
                or body_data.get("request_id")
                or ""
            ).strip()
            if idempotency_key and (
                len(idempotency_key) > 128
                or not re.fullmatch(r"[A-Za-z0-9._:-]+", idempotency_key)
            ):
                return 400, {"ok": False, "status": "invalid_idempotency_key", "error": "Invalid Idempotency-Key format."}

            with _FMSTAR_TASKS_LOCK:
                existing_id = _VIDEO_IDEMPOTENCY.get(idempotency_key) if idempotency_key else None
                existing_task = FMSTAR_TASKS.get(existing_id) if existing_id else None
                if existing_task is not None:
                    replay = dict(existing_task)
                    return 202, {
                        "ok": True,
                        "task_id": replay["id"],
                        "status": replay["status"],
                        "video_url": replay.get("video_url"),
                        "error": replay.get("error"),
                        "idempotent_replay": True,
                    }

                task_id = str(uuid.uuid4())
                task_entry = {
                    "id": task_id,
                    "status": "queued",
                    "created_at": time.time(),
                    "updated_at": time.time(),
                    "generation_mode": "image_to_video" if reference_image else "text_to_video",
                }
                FMSTAR_TASKS[task_id] = task_entry
                while len(FMSTAR_TASKS) > _MAX_STORED_TASKS:
                    oldest_key = next(iter(FMSTAR_TASKS))
                    FMSTAR_TASKS.pop(oldest_key, None)
                    for old_key, old_task_id in list(_VIDEO_IDEMPOTENCY.items()):
                        if old_task_id == oldest_key:
                            _VIDEO_IDEMPOTENCY.pop(old_key, None)
                if idempotency_key:
                    _VIDEO_IDEMPOTENCY[idempotency_key] = task_id
                    while len(_VIDEO_IDEMPOTENCY) > 500:
                        _VIDEO_IDEMPOTENCY.pop(next(iter(_VIDEO_IDEMPOTENCY)), None)

            try:
                _VIDEO_JOB_EXECUTOR.submit(
                    _run_video_generation_job,
                    task_id,
                    prompt,
                    reference_image,
                    body_data.get("duration", 5),
                    body_data.get("aspect_ratio", "9:16"),
                )
            except Exception:
                with _FMSTAR_TASKS_LOCK:
                    task_entry.update({
                        "status": "failed",
                        "updated_at": time.time(),
                        "error": "تعذر بدء مهمة الفيديو على خادم FMStar.",
                        "error_code": "video_worker_unavailable",
                    })
                return 503, {"ok": False, "status": "video_worker_unavailable", "error": task_entry["error"]}

            return 202, {
                "ok": True,
                "degraded": False,
                "task_id": task_id,
                "status": "queued",
                "generation_mode": task_entry["generation_mode"],
                "preview": "تم قبول مهمة الفيديو. يجري تنفيذها في الخلفية عبر OmniRoot.",
            }

        if reference_image:
            return 400, {
                "ok": False,
                "status": "unsupported_image_mode",
                "error": "الصورة المرجعية مدعومة حالياً لمسار توليد الفيديو فقط."
            }

        task_id = str(uuid.uuid4())[:8]
        task_entry = {
            "id": task_id,
            "status": "running",
            "created_at": time.time(),
            "agent": agent,
            "mode": mode,
            "prompt": prompt
        }
        _store_task(task_id, task_entry)
        result = _omniroute_chat(prompt, system_text=system_prompt, agent=agent, mode=mode)
        with _FMSTAR_TASKS_LOCK:
            task_entry["status"] = "completed" if result.get("ok") and not result.get("degraded") else ("degraded" if result.get("degraded") else "failed")
            task_entry["result"] = result
        return 200, {
            "ok": result.get("ok", True),
            "degraded": bool(result.get("degraded", False)),
            "task_id": task_id,
            "status": task_entry["status"],
            "provider": result.get("provider"),
            "agent": result.get("agent", agent),
            "model": result.get("model", ""),
            "preview": result.get("preview", ""),
            "note": result.get("note", ""),
            "error": result.get("error", ""),
            "diagnostics": result.get("diagnostics", []),
        }

    if parsed_path == "/api/v1/mcp/call":
        gateway_url = resolve_mcp_gateway_url()
        if not gateway_url:
            return 503, {"ok": False, "error": "MCP gateway is not configured on this backend."}
        upstream = str(body_data.get("upstream") or "").strip()
        tool_name = str(body_data.get("tool_name") or "").strip()
        arguments = body_data.get("arguments") or {}
        if not isinstance(arguments, dict) or not upstream or not tool_name:
            return 400, {"ok": False, "error": "upstream, tool_name, and object arguments are required."}
        try:
            from scripts.mcp_compute import MCPStreamableHTTPClient
            client = MCPStreamableHTTPClient(url=gateway_url, token=(os.getenv("FMSTAR_MCP_GATEWAY_TOKEN") or "").strip(), timeout=20)
            result = client.call_tool("call_readonly_documentation_tool", {
                "upstream": upstream,
                "tool_name": tool_name,
                "arguments": arguments,
            })
            return 200, {"ok": True, "gateway": "FMStar MCP Gateway", "upstream": upstream, "tool": tool_name, "result": result}
        except Exception as exc:
            return 502, {"ok": False, "error": "MCP gateway call failed safely.", "detail": str(exc)[:300]}

    if parsed_path == "/api/v1/tasks":
        task_id = str(body_data.get("task_id") or "").strip()
        with _FMSTAR_TASKS_LOCK:
            if task_id:
                task = FMSTAR_TASKS.get(task_id)
                if not task:
                    return 404, {"ok": False, "error": "task not found"}
                return 200, {"ok": True, "task": task}
            recent = list(FMSTAR_TASKS.values())[-20:]
        return 200, {"ok": True, "count": len(recent), "tasks": recent}

    return None
# --- END FMSTAR API V1 GATEWAY ---

def resolve_mcp_gateway_url():
    """Normalize Render's host-only fromService value or a full MCP endpoint URL."""
    raw = (os.getenv("FMSTAR_MCP_GATEWAY_URL") or "").strip().rstrip("/")
    if not raw:
        return ""
    if "://" not in raw:
        raw = "https://" + raw
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme != "https" and parsed.hostname not in ("localhost", "127.0.0.1", "::1"):
        return ""
    if parsed.path in ("", "/"):
        raw = raw + "/mcp"
    return raw

def get_mcp_config():
    try:
        from scripts.provider_auth import provider_status
        providers = provider_status()
    except Exception:
        providers = {}
    return {
        "mcp_enabled": os.getenv("MCP_ENABLED", "true").strip().lower() == "true",
        "mcp_eagle_superstars": os.getenv("MCP_EAGLE_SUPERSTARS", "true").strip().lower() == "true",
        "mcp_server_url": (os.getenv("MCP_SERVER_URL") or "").strip(),
        "gateway_configured": bool(resolve_mcp_gateway_url()),
        "gateway_url": resolve_mcp_gateway_url() or None,
        "gateway_auth_configured": bool((os.getenv("FMSTAR_MCP_GATEWAY_TOKEN") or "").strip()),
        "providers": providers,
    }

class ThreadingSimpleServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True

class FMStarHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        # Suppress noisy logging
        pass

    def _apply_strict_security_headers(self):
        self._custom_cors_applied = True
        resolved_origin = resolve_cors_origin(self.headers.get("Origin", ""))
        self.send_header("Access-Control-Allow-Origin", resolved_origin)
        self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, PATCH, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Requested-With, X-FMStar-Key")
        self.send_header("Access-Control-Allow-Credentials", "true")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")

    def _get_client_ip(self) -> str:
        xff = self.headers.get("X-Forwarded-For", "")
        if xff:
            return xff.split(",")[0].strip()
        return self.client_address[0] if self.client_address else "unknown"

    def _safe_content_length(self, max_bytes: int = 1048576):
        try:
            length = int(self.headers.get("Content-Length", 0) or 0)
        except (TypeError, ValueError):
            return None, "Invalid Content-Length header"
        if length < 0 or length > max_bytes:
            return None, "Payload too large"
        return length, None

    def _send_json(self, status_code: int, payload, strict_security: bool = False):
        try:
            raw_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            accept_enc = (self.headers.get("Accept-Encoding") or "").lower()
            use_gzip = "gzip" in accept_enc and len(raw_bytes) >= 500
            out_bytes = gzip.compress(raw_bytes) if use_gzip else raw_bytes
            self.send_response(status_code)
            if strict_security:
                self._apply_strict_security_headers()
            else:
                self.send_header("Access-Control-Allow-Origin", resolve_cors_origin(self.headers.get("Origin")))
            self.send_header("Content-Type", "application/json; charset=utf-8")
            if use_gzip:
                self.send_header("Content-Encoding", "gzip")
                self.send_header("Vary", "Accept-Encoding")
            self.send_header("Content-Length", str(len(out_bytes)))
            self.end_headers()
            self.wfile.write(out_bytes)
        except (ConnectionResetError, BrokenPipeError):
            pass

    def end_headers(self):
        headers_buf = getattr(self, '_headers_buffer', [])
        has_acao = any(b'access-control-allow-origin:' in h.lower() for h in headers_buf)
        if not getattr(self, "_custom_cors_applied", False) and not has_acao:
            self.send_header('Access-Control-Allow-Origin', resolve_cors_origin(self.headers.get('Origin')))
            self.send_header('Vary', 'Origin')
            self.send_header('Access-Control-Allow-Methods', 'GET, POST, PUT, PATCH, DELETE, OPTIONS')
            self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization, X-Requested-With, X-FMStar-Key')
        has_conn = any(b'connection:' in h.lower() for h in headers_buf)
        if not has_conn:
            self.send_header('Connection', 'close')
        super().end_headers()

    def do_OPTIONS(self):
        try:
            self.send_response(204)
            if self.path == '/api/generate':
                self._apply_strict_security_headers()
            else:
                self._custom_cors_applied = True
                self.send_header("Access-Control-Allow-Origin", resolve_cors_origin(self.headers.get("Origin")))
                self.send_header("Vary", "Origin")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, PATCH, DELETE, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Requested-With, X-FMStar-Key")
            self.send_header("Access-Control-Max-Age", "86400")
            self.end_headers()
        except Exception:
            pass

    def do_POST(self):
        parsed_post_path = urllib.parse.urlparse(self.path).path
        if parsed_post_path in ("/api/v1/studio/generate", "/api/v1/tasks", "/api/v1/bridge/run", "/api/v1/mcp/call"):
            try:
                if not check_rate_limit(self._get_client_ip(), limit=20, window_seconds=60):
                    self._send_json(429, {"ok": False, "error": "Too Many Requests, please slow down."})
                    return

                content_length, len_err = self._safe_content_length(max_bytes=(8 * 1024 * 1024 if parsed_post_path == "/api/v1/studio/generate" else 262144))
                if len_err:
                    self._send_json(400, {"ok": False, "error": len_err})
                    return

                raw_body = self.rfile.read(content_length) if content_length > 0 else b"{}"
                try:
                    body_data = json.loads(raw_body.decode("utf-8")) if raw_body.strip() else {}
                    if not isinstance(body_data, dict):
                        body_data = {}
                except Exception:
                    raw_bytes = json.dumps({"ok": False, "error": "Invalid JSON body"}, ensure_ascii=False).encode("utf-8")
                    self.send_response(400)
                    self.send_header("Access-Control-Allow-Origin", resolve_cors_origin(self.headers.get("Origin")))
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Length", str(len(raw_bytes)))
                    self.end_headers()
                    self.wfile.write(raw_bytes)
                    return

                _v1_res = handle_fmstar_v1_post(self, parsed_post_path, body_data)
                if _v1_res is not None:
                    _code, _payload = _v1_res
                    _raw_bytes = json.dumps(_payload, ensure_ascii=False).encode("utf-8")
                    self.send_response(_code)
                    self.send_header("Access-Control-Allow-Origin", resolve_cors_origin(self.headers.get("Origin")))
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.send_header("Content-Length", str(len(_raw_bytes)))
                    self.end_headers()
                    self.wfile.write(_raw_bytes)
                    return
            except Exception as exc:
                _err_bytes = json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8")
                self.send_response(500)
                self.send_header("Access-Control-Allow-Origin", resolve_cors_origin(self.headers.get("Origin")))
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(_err_bytes)))
                self.end_headers()
                self.wfile.write(_err_bytes)
                return

        if self.path.startswith('/internal/'):
            try:
                content_length, len_err = self._safe_content_length()
                if len_err:
                    self._send_json(400, {"status": "error", "message": len_err})
                    return
                post_data = self.rfile.read(content_length) if content_length else b""
                req = urllib.request.Request(
                    f"http://127.0.0.1:8001{self.path}",
                    data=post_data,
                    headers={
                        "Content-Type": self.headers.get("Content-Type", "application/json"),
                        "X-FMStar-Key": self.headers.get("X-FMStar-Key", os.getenv("FMSTAR_SECRET_KEY", ""))
                    },
                    method="POST"
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    resp_data = resp.read()
                    self.send_response(resp.status)
                    self.send_header('Content-Type', 'application/json; charset=utf-8')
                    self.send_header('Access-Control-Allow-Origin', resolve_cors_origin(self.headers.get('Origin')))
                    self.end_headers()
                    self.wfile.write(resp_data)
            except urllib.error.HTTPError as he:
                self.send_response(he.code)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Access-Control-Allow-Origin', resolve_cors_origin(self.headers.get('Origin')))
                self.end_headers()
                self.wfile.write(he.read())
            except Exception as e:
                self._send_json(500, {"status": "error", "message": str(e)})
            return

        if self.path == '/generate':
            try:
                content_length, len_err = self._safe_content_length()
                if len_err:
                    self._send_json(400, {"status": "error", "message": len_err})
                    return
                post_data = self.rfile.read(content_length) if content_length else b"{}"
                try:
                    data = json.loads(post_data.decode('utf-8')) if post_data.strip() else {}
                except Exception:
                    data = {}
                lyrics = data.get('text', '')

                try:
                    from song_engine import generate_song_music
                    audio_file = generate_song_music(lyrics)
                except Exception:
                    audio_file = None

                if not audio_file:
                    self._send_json(503, {
                        "status": "provider_unavailable",
                        "ok": False,
                        "error": "لم يتم إنشاء ملف صوتي؛ محرك الموسيقى غير مربوط بمزود إنتاج فعلي بعد.",
                        "lyrics": lyrics
                    })
                    return

                snippet = lyrics[:20] if len(lyrics) >= 20 else lyrics
                res_data = {
                    "status": "success",
                    "message": f"تم إنشاء الملف الصوتي فعلياً لكلمات: ({snippet}...)",
                    "audio_url": f"/public/{audio_file}",
                    "lyrics": lyrics
                }
                self._send_json(200, res_data)
            except Exception as e:
                self._send_json(500, {"status": "error", "message": str(e)})
            return

        if self.path == '/api/v1/audio/architect':
            try:
                content_length, len_err = self._safe_content_length()
                if len_err:
                    self._send_json(400, {"error": len_err})
                    return
                post_data = self.rfile.read(content_length) if content_length else b"{}"
                req_data = json.loads(post_data.decode('utf-8')) if post_data.strip() else {}

                from fmstar_audio_architect import FMStarAudioArchitect
                architect = FMStarAudioArchitect()
                result = architect.process_song_architecture(
                    lyrics_raw=req_data.get('lyrics', req_data.get('prompt', '')),
                    genre=req_data.get('genre', 'Euro-Disco / 80s Synth-Pop'),
                    bpm=int(req_data.get('bpm', 120)),
                    vocal_tone=req_data.get('vocal_tone', 'Romantic & Energetic')
                )
                self._send_json(200, result)
            except Exception as e:
                self._send_json(500, {"error": str(e)})
            return

        if self.path == '/api/v1/ether/chat':
            try:
                content_length, len_err = self._safe_content_length()
                if len_err:
                    self._send_json(400, {"error": len_err})
                    return
                post_data = self.rfile.read(content_length) if content_length else b"{}"
                req_data = json.loads(post_data.decode('utf-8')) if post_data.strip() else {}

                from fmstar_ether_voice import fmstar_ether_voice
                user_id = req_data.get('user_id', 'default_user')
                user_input = req_data.get('message', req_data.get('prompt', ''))
                history = req_data.get('history', [])

                reply = fmstar_ether_voice(user_id, user_input, history)
                self._send_json(200, {"reply": reply, "user_id": user_id})
            except Exception as e:
                self._send_json(500, {"error": str(e)})
            return

        if self.path == '/api/generate-ether':
            try:
                content_length, len_err = self._safe_content_length()
                if len_err:
                    self._send_json(400, {"error": len_err})
                    return
                post_data = self.rfile.read(content_length) if content_length else b"{}"
                req_data = json.loads(post_data.decode('utf-8')) if post_data.strip() else {}
                user_input = req_data.get('prompt', '')

                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream; charset=utf-8')
                self.send_header('Cache-Control', 'no-cache')
                self.send_header('Connection', 'keep-alive')
                self.send_header('Access-Control-Allow-Origin', resolve_cors_origin(self.headers.get('Origin')))
                self.end_headers()

                from ether_streaming_service import omni_route_intent, generate_stream_engine
                intent = omni_route_intent(user_input)
                for chunk in generate_stream_engine(user_input, intent):
                    self.wfile.write(chunk.encode('utf-8'))
                    self.wfile.flush()
            except Exception:
                pass
            return

        if self.path == '/api/generate':
            try:
                # 1. Rate Limiting (10 طلبات في الدقيقة لكل مستخدم)
                client_ip = self._get_client_ip()
                if not check_rate_limit(client_ip, limit=10, window_seconds=60):
                    self._send_json(429, {"error": "Too Many Requests, please slow down."}, strict_security=True)
                    return

                content_length, len_err = self._safe_content_length(max_bytes=65536)
                if len_err or content_length <= 0:
                    self._send_json(400, {"error": len_err or "Invalid input data"}, strict_security=True)
                    return

                post_data = self.rfile.read(content_length)
                content_type = self.headers.get('Content-Type', '')

                name = ''
                occasion = ''
                style = ''
                details = ''
                mode = ''
                text = ''
                tool = ''
                dialect = ''
                prompt = ''
                agent = 'auto'
                gender = 'male'

                if 'application/json' in content_type:
                    try:
                        req = json.loads(post_data.decode('utf-8'))
                        tool = sanitize_text_input(req.get('tool', ''))
                        dialect = sanitize_text_input(req.get('dialect', ''))
                        prompt = sanitize_text_input(req.get('prompt', ''))
                        mode = sanitize_text_input(req.get('mode', ''))
                        text = sanitize_text_input(req.get('text', ''))
                        name = sanitize_text_input(req.get('name', ''))
                        occasion = sanitize_text_input(req.get('occasion', ''))
                        style = sanitize_text_input(req.get('style', ''))
                        details = sanitize_text_input(req.get('details', ''))
                        agent = (sanitize_text_input(req.get('agent', 'auto')) or 'auto').lower()
                        gender = sanitize_text_input(req.get('gender', 'male')) or 'male'
                    except Exception:
                        self._send_json(400, {"error": "Invalid input data"}, strict_security=True)
                        return
                else:
                    raw_text = post_data.decode('utf-8', errors='ignore')
                    for field in ['name', 'occasion', 'style', 'details', 'text', 'mode', 'tool', 'dialect', 'prompt', 'agent']:
                        pattern = f'name="{field}"\r\n\r\n'
                        if pattern in raw_text:
                            val = sanitize_text_input(raw_text.split(pattern)[1].split('\r\n')[0].strip())
                            if field == 'name': name = val
                            elif field == 'occasion': occasion = val
                            elif field == 'style': style = val
                            elif field == 'details': details = val
                            elif field == 'text': text = val
                            elif field == 'mode': mode = val
                            elif field == 'tool': tool = val
                            elif field == 'dialect': dialect = val
                            elif field == 'prompt': prompt = val
                            elif field == 'agent': agent = (val or 'auto').lower()

                # إصدار كوكي جلسة محمي بمعايير صارمة
                cookie_header = self.headers.get('Cookie', '')
                new_session_token = None
                if 'session_token=' not in cookie_header:
                    new_session_token = secrets.token_hex(32)

                if prompt or (tool and not name and not mode):
                    if not prompt:
                        self._send_json(400, {"error": "Invalid input data"}, strict_security=True)
                        return

                    safe_tool = tool or "أغنية / قصيدة"
                    safe_dialect = dialect or "سينمائي، ليلي"
                    mode_key = (mode or safe_tool).strip().lower()
                    if mode_key in ("فيديو", "video", "film", "cinematic"):
                        system_text = "أنت مخرج ومنتج فيديو محترف في FMStar. حوّل الفكرة إلى حزمة إنتاج فيديو عملية بالعربية: عنوان، ملخص، سيناريو، تقسيم مشاهد مرقم مع المدة، وصف بصري، حركة الكاميرا والشخصيات، الحوار والتعليق الصوتي، الموسيقى والمؤثرات، وموجهات توليد الصور والفيديو لكل مشهد. حافظ على اتساق الشخصيات. لا تدّعِ إنشاء ملف فيديو فعلي؛ أنت تُنتج خطة وسيناريو وموجهات قابلة للإرسال لمحرك فيديو."
                    elif mode_key in ("قصيدة", "poetry", "poem"):
                        system_text = "أنت شاعر عربي محترف. اكتب قصيدة أصلية متماسكة وجميلة وفق الفكرة والنمط واللهجة المطلوبة. تجنب الحشو والتكرار، وقدم عنواناً مناسباً."
                    elif mode_key in ("أغنية", "song", "music"):
                        system_text = "أنت كاتب أغانٍ ومنتج موسيقي. أنشئ كلمات أغنية أصلية منظمة إلى مقاطع ولازمة، ثم أضف وصفاً عملياً للحن والإيقاع والآلات والمزاج والأداء الصوتي. لا تدّعِ إنشاء ملف صوتي فعلي."
                    else:
                        system_text = "أنت مساعد إبداعي في استوديو FMStar. أنشئ مسودة أصلية مفيدة وفق نوع العمل المطلوب."

                    bridge_res = _omniroute_chat(
                        f"الأداة: {safe_tool}\nالنمط: {safe_dialect}\nالفكرة: {prompt}",
                        system_text=system_text,
                        agent=agent,
                        mode=mode_key,
                    )
                    if not bridge_res.get("ok") or bridge_res.get("degraded") or not bridge_res.get("preview"):
                        self._send_json(503, {
                            "ok": False,
                            "status": "provider_unavailable",
                            "error": "لم يتم إنشاء المحتوى لأن اتصال OmniRoot أو مزود الذكاء الاصطناعي غير متاح حالياً. لم نعرض نتيجة وهمية.",
                            "provider_status": bridge_res.get("provider", "unavailable"),
                            "diagnostics": bridge_res.get("diagnostics", []),
                        }, strict_security=True)
                        return

                    generated_text = bridge_res["preview"]
                    if mode_key in ("فيديو", "video", "film", "cinematic"):
                        artifact_type = "video_storyboard"
                        notice = "تم إنشاء السيناريو وخطة المشاهد وموجهات الإنتاج فقط. ملف الفيديو النهائي يحتاج إلى ربط محرك توليد فيديو فعلي."
                        media_status = "awaiting_video_provider"
                    elif mode_key in ("قصيدة", "poetry", "poem"):
                        artifact_type = "poem_text"
                        notice = "تم إنشاء النص الشعري. الإلقاء الصوتي يحتاج إلى محرك صوت متصل."
                        media_status = "text_ready"
                    elif mode_key in ("أغنية", "song", "music"):
                        artifact_type = "song_lyrics_and_brief"
                        notice = "تم إنشاء الكلمات والوصف الموسيقي. الملف الصوتي النهائي يحتاج إلى محرك موسيقى متصل."
                        media_status = "awaiting_audio_provider"
                    else:
                        artifact_type = "creative_draft"
                        notice = ""
                        media_status = "text_ready"

                    res_data = {
                        "status": "success",
                        "ok": True,
                        "engine": bridge_res.get("provider", "OmniRoot"),
                        "model": bridge_res.get("model", ""),
                        "tool": safe_tool,
                        "mode": mode_key,
                        "dialect": safe_dialect,
                        "artifact_type": artifact_type,
                        "media_status": media_status,
                        "notice": notice,
                        "result": generated_text
                    }
                elif name or occasion or (style and not mode):
                    target_name = name if name else 'صديقنا الغالي'
                    occasion_str = occasion if occasion else 'مفاجأة'
                    style_str = style if style else 'طرب'
                    lyrics = (
                        f"🎁 إهداء خاص إلى: {target_name} بمناسبة {occasion_str}\n"
                        f"━━━━━━━━━━━━━━━━━━━━━━\n"
                        f"يا هلا بنور العين وأغلى الحبايب.. {target_name}\n"
                        f"في يومك السعيد غنت لك كل السحايب\n"
                        f"لك في القلب معزة وعزيمة تطيب وتصايب\n"
                        f"عسى أيامك هنا وسعادة وما تفارقها الرغائب!\n"
                        f"━━━━━━━━━━━━━━━━━━━━━━\n"
                        f"🎵 النمط الموسيقي المطلوب: {style_str}\n"
                        f"✨ {details if details else 'أجمل التهاني القلبية'}"
                    )
                    res_data = {
                        "status": "draft_ready",
                        "ok": True,
                        "artifact_type": "dedication_lyrics_template",
                        "media_status": "text_only",
                        "notice": "هذه مسودة نصية محلية؛ لم يتم إنشاء ملف صوتي أو فيديو.",
                        "lyrics": lyrics,
                        "result": lyrics
                    }
                else:
                    from poetry_engine import generate_poetry_recitation
                    from song_engine import generate_song_music
                    if mode == "song":
                        audio_file = generate_song_music(text=text)
                        if not audio_file:
                            self._send_json(503, {"ok": False, "status": "provider_unavailable", "error": "محرك إنتاج الأغاني الصوتية غير مربوط بمزود فعلي بعد."}, strict_security=True)
                            return
                        res_data = {
                            "status": "success",
                            "ok": True,
                            "mode": "song",
                            "audio_url": f"/public/{audio_file}",
                            "audio_file": audio_file
                        }
                    else:
                        audio_file = generate_poetry_recitation(text=text, dialect=dialect or 'fus_ha_modern', gender=gender)
                        if not audio_file:
                            self._send_json(503, {"ok": False, "status": "provider_unavailable", "error": "محرك الإلقاء الصوتي غير مربوط بمزود صوت فعلي أو ملف صوت صالح بعد."}, strict_security=True)
                            return
                        res_data = {
                            "status": "success",
                            "ok": True,
                            "mode": "poetry",
                            "dialect": dialect or 'fus_ha_modern',
                            "gender": gender,
                            "audio_url": f"/public/{audio_file}",
                            "audio_file": audio_file
                        }

                self.send_response(200)
                self._apply_strict_security_headers()
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                if new_session_token:
                    self.send_header(
                        'Set-Cookie',
                        f'session_token={new_session_token}; Path=/; Max-Age=3600; HttpOnly; Secure; SameSite=Strict'
                    )
                self.end_headers()
                self.wfile.write(json.dumps(res_data, ensure_ascii=False).encode('utf-8'))
            except Exception as e:
                self.send_response(500)
                self._apply_strict_security_headers()
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.end_headers()
                self.wfile.write(json.dumps({"error": str(e), "status": "error"}).encode('utf-8'))
            return

        if self.path == '/api/evaluate':
            try:
                content_length, len_err = self._safe_content_length()
                if len_err:
                    self._send_json(400, {"error": len_err})
                    return
                post_data = self.rfile.read(content_length) if content_length else b"{}"
                req = json.loads(post_data.decode('utf-8')) if post_data.strip() else {}
                content = req.get('content', req.get('text', ''))
                model = req.get('model', 'respan/span-01-lite')

                from respan_evaluator import evaluate_response_respan
                eval_result = evaluate_response_respan(content=content, model=model)
                self._send_json(200, eval_result)
            except Exception as e:
                self._send_json(500, {"error": str(e)})
            return

        if self.path == '/api/v1/tracks':
            try:
                content_length, len_err = self._safe_content_length()
                if len_err:
                    self._send_json(400, {"error": len_err})
                    return
                post_data = self.rfile.read(content_length) if content_length else b"{}"
                track_data = json.loads(post_data.decode('utf-8')) if post_data.strip() else {}
                if not isinstance(track_data, dict):
                    track_data = {}
                track_data['id'] = str(int(time.time() * 1000))
                track_data['created_at'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
                self._send_json(200, {"status": "success", "track": track_data})
            except Exception as e:
                self._send_json(500, {"error": str(e)})
            return

        if self.path == '/api/fmstar/generate':
            try:
                content_length, len_err = self._safe_content_length()
                if len_err:
                    self._send_json(400, {"status": "error", "error": len_err})
                    return
                post_data = self.rfile.read(content_length) if content_length else b"{}"
                try:
                    data = json.loads(post_data.decode('utf-8')) if post_data.strip() else {}
                except Exception:
                    data = {}

                prompt = data.get('prompt', 'مشهد سينمائي مع صوت محيطي')
                ratio = data.get('ratio', '16:9')
                profile = data.get('dsp_profile', 'hybrid')

                self._send_json(503, {
                    "ok": False,
                    "status": "provider_unavailable",
                    "video_url": None,
                    "prompt": prompt,
                    "requested_profile": profile,
                    "aspect_ratio": ratio,
                    "notice": "محرك LTX الموجود حالياً لا ينفذ توليد فيديو فعلياً على هذه الخدمة. لم يتم إنشاء ملف تجريبي أو رابط وهمي."
                })
            except Exception as e:
                self._send_json(500, {"status": "error", "error": str(e)})
            return

        if self.path == '/api/creations/export-pdf' or self.path == '/api/v1/creations/export-pdf':
            try:
                content_length, len_err = self._safe_content_length()
                if len_err:
                    self._send_json(400, {"error": len_err})
                    return
                post_data = self.rfile.read(content_length) if content_length else b"{}"
                try:
                    payload = json.loads(post_data.decode('utf-8')) if post_data.strip() else {}
                except Exception:
                    self._send_json(400, {"error": "Invalid JSON body"})
                    return
                if not isinstance(payload, dict):
                    payload = {}

                def _pdf_safe(val: str) -> str:
                    ascii_val = str(val).encode('ascii', 'replace').decode('ascii')
                    return ascii_val.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')

                title = payload.get('title', 'Creation Metadata - FMStar Studio')
                creation_type = payload.get('type', 'poetry / music')
                dialect = payload.get('dialect', 'modern')
                text_content = payload.get('text', 'FMStar Studio creative output')
                timestamp = payload.get('created_at', time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()))
                author = payload.get('author', 'FMStar Studio AI Architect')

                stream_body = (
                    f"BT\n"
                    f"/F1 20 Tf\n50 780 Td\n(FMSTAR STUDIO - CREATION METADATA) Tj\n"
                    f"/F1 12 Tf\n0 -30 Td\n(Title: {_pdf_safe(title)}) Tj\n"
                    f"0 -20 Td\n(Type: {_pdf_safe(creation_type)}) Tj\n"
                    f"0 -20 Td\n(Dialect / Style: {_pdf_safe(dialect)}) Tj\n"
                    f"0 -20 Td\n(Author / Engine: {_pdf_safe(author)}) Tj\n"
                    f"0 -20 Td\n(Date: {_pdf_safe(timestamp)}) Tj\n"
                    f"0 -35 Td\n(Content Summary:) Tj\n"
                    f"/F1 10 Tf\n0 -20 Td\n({_pdf_safe(text_content[:200])}) Tj\n"
                    f"ET\n"
                )
                stream_bytes = stream_body.encode('latin1', 'replace')
                objs = [
                    b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
                    b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
                    b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n",
                    f"4 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n".encode('latin1') + stream_bytes + b"endstream\nendobj\n",
                    b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
                ]
                pdf_buf = bytearray(b"%PDF-1.4\n")
                offsets = []
                for obj in objs:
                    offsets.append(len(pdf_buf))
                    pdf_buf.extend(obj)
                xref_start = len(pdf_buf)
                pdf_buf.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode('latin1'))
                for off in offsets:
                    pdf_buf.extend(f"{off:010d} 00000 n \n".encode('latin1'))
                pdf_buf.extend(f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_start}\n%%EOF".encode('latin1'))
                pdf_bytes = bytes(pdf_buf)

                self.send_response(200)
                self.send_header('Content-Type', 'application/pdf')
                self.send_header('Content-Length', str(len(pdf_bytes)))
                self.send_header('Content-Disposition', 'attachment; filename="creation_metadata.pdf"')
                self.send_header('Access-Control-Allow-Origin', resolve_cors_origin(self.headers.get('Origin')))
                self.end_headers()
                self.wfile.write(pdf_bytes)
            except Exception as e:
                self._send_json(500, {"error": str(e)})
            return

        if self.path in ('/api/creations/batch-download', '/api/v1/creations/batch-download', '/api/creations/download-zip'):
            try:
                content_length, len_err = self._safe_content_length()
                if len_err:
                    self._send_json(400, {"error": len_err})
                    return
                post_data = self.rfile.read(content_length) if content_length else b"[]"
                try:
                    req_data = json.loads(post_data.decode('utf-8')) if post_data.strip() else []
                except Exception:
                    self._send_json(400, {"error": "Invalid JSON body"})
                    return
                if isinstance(req_data, dict):
                    file_list = req_data.get('file_paths', [])
                elif isinstance(req_data, list):
                    file_list = req_data
                else:
                    file_list = []

                zip_buffer = io.BytesIO()
                with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
                    for item in file_list:
                        fname = os.path.basename(str(item))
                        if not fname or fname in (".", ".."):
                            continue
                        found = False
                        for candidate_path in [os.path.join("public", fname), os.path.join("static", fname), os.path.join("outputs", fname)]:
                            if os.path.exists(candidate_path) and os.path.isfile(candidate_path):
                                zf.write(candidate_path, arcname=fname)
                                found = True
                                break
                        if not found:
                            zf.writestr(fname, f"Creation Item: {fname}\nGenerated by FMStar Studio\nStatus: Archived")

                zip_buffer.seek(0)
                zip_bytes = zip_buffer.getvalue()

                self.send_response(200)
                self.send_header('Content-Type', 'application/zip')
                self.send_header('Content-Length', str(len(zip_bytes)))
                self.send_header('Content-Disposition', 'attachment; filename="Gemini_Mira_Creations.zip"')
                self.send_header('Access-Control-Allow-Origin', resolve_cors_origin(self.headers.get('Origin')))
                self.end_headers()
                self.wfile.write(zip_bytes)
            except Exception as e:
                self._send_json(500, {"error": str(e)})
            return

        if self.path == '/api/v1/share':
            try:
                content_length, len_err = self._safe_content_length()
                if len_err:
                    self._send_json(400, {"error": len_err})
                    return
                post_data = self.rfile.read(content_length) if content_length else b"{}"
                try:
                    req_data = json.loads(post_data.decode('utf-8')) if post_data.strip() else {}
                except Exception:
                    self._send_json(400, {"error": "Invalid JSON body"})
                    return
                if not isinstance(req_data, dict):
                    req_data = {}
                title = req_data.get('title', 'إبداع صوت الأثير الجديد')
                audio_url = req_data.get('audio_url')
                if not isinstance(audio_url, str) or not audio_url.strip():
                    self._send_json(400, {"ok": False, "error": "audio_url must reference a real generated media asset."})
                    return

                share_res = generate_shareable_creation(title, audio_url)
                self._send_json(200, share_res)
            except Exception as e:
                self._send_json(500, {"error": str(e)})
            return

        if self.path == '/api/agent/chat':
            try:
                content_length, len_err = self._safe_content_length()
                if len_err:
                    self._send_json(400, {"ok": False, "error": len_err})
                    return
                post_data = self.rfile.read(content_length) if content_length else b"{}"
                try:
                    req_data = json.loads(post_data.decode('utf-8')) if post_data.strip() else {}
                except Exception:
                    self._send_json(400, {"ok": False, "error": "Invalid JSON body"})
                    return
                if not isinstance(req_data, dict):
                    req_data = {}
                self._send_json(200, handle_agent_chat_payload(req_data))
            except Exception as e:
                self._send_json(500, {"ok": False, "error": str(e)})
            return

        try:
            self.send_response(404)
            self.end_headers()
        except Exception:
            pass

    def do_GET(self):
        try:
            parsed = urllib.parse.urlparse(self.path)
            path_only = parsed.path
            query_params = urllib.parse.parse_qs(parsed.query)

            # Private, read-only OmniRoute auth diagnostic. Never returns credentials or upstream body.
            if path_only == "/internal/diagnostics/omniroute-auth":
                if not check_rate_limit("omni-auth-diagnostic:" + self._get_client_ip(), limit=5, window_seconds=60):
                    self._send_json(429, {"ok": False, "status": "rate_limited"}, strict_security=True)
                    return
                expected_token = (os.getenv("FMSTAR_DIAGNOSTICS_TOKEN") or os.getenv("SECRET_KEY") or "").strip()
                supplied_token = (self.headers.get("X-FMStar-Key") or "").strip()
                auth_header = (self.headers.get("Authorization") or "").strip()
                if not supplied_token and auth_header.lower().startswith("bearer "):
                    supplied_token = auth_header[7:].strip()
                if not expected_token:
                    self._send_json(503, {"ok": False, "status": "diagnostics_auth_not_configured"}, strict_security=True)
                    return
                if not supplied_token or not hmac.compare_digest(supplied_token, expected_token):
                    self._send_json(401, {"ok": False, "status": "diagnostics_unauthorized"}, strict_security=True)
                    return

                base = (os.getenv("OMNIROOT_BASE_URL") or os.getenv("OMNIROUTE_BASE_URL") or "").strip().rstrip("/")
                omni_key = (os.getenv("OMNIROOT_API_KEY") or os.getenv("OMNIROUTE_API_KEY") or "").strip()
                if not base or not omni_key:
                    self._send_json(200, {
                        "ok": False, "authenticated": False,
                        "status": "omniroute_not_configured",
                        "base_url_configured": bool(base),
                        "api_key_configured": bool(omni_key)
                    }, strict_security=True)
                    return

                parsed_base = urllib.parse.urlsplit(base)
                if (parsed_base.scheme != "https" or parsed_base.hostname != "omniroute-1fuz.onrender.com"
                        or parsed_base.username or parsed_base.password or parsed_base.query
                        or parsed_base.fragment or parsed_base.port not in (None, 443)):
                    self._send_json(200, {
                        "ok": False, "authenticated": False,
                        "status": "omniroute_base_url_rejected",
                        "base_url_configured": True,
                        "api_key_configured": True
                    }, strict_security=True)
                    return

                api_base = base if parsed_base.path.rstrip("/").endswith(("/v1", "/api/v1")) else base + "/v1"
                if parsed_base.path.rstrip("/").endswith("/api/v1"):
                    api_base = base
                elif parsed_base.path.rstrip("/").endswith("/v1"):
                    api_base = base
                endpoint = api_base.rstrip("/") + "/videos/generations"
                req = urllib.request.Request(
                    endpoint,
                    headers={
                        "Accept": "application/json",
                        "Authorization": "Bearer " + omni_key,
                        "User-Agent": "FMStar-Auth-Diagnostic/1.0"
                    },
                    method="GET"
                )
                try:
                    with urllib.request.urlopen(req, timeout=15) as upstream:
                        raw = json.loads(upstream.read(2 * 1024 * 1024).decode("utf-8", errors="replace") or "{}")
                        items = raw.get("data", []) if isinstance(raw, dict) else []
                        if not isinstance(items, list):
                            items = []
                        video_count = sum(
                            1 for item in items
                            if isinstance(item, dict) and item.get("type") == "video"
                        )
                        self._send_json(200, {
                            "ok": upstream.status == 200,
                            "authenticated": upstream.status == 200,
                            "status": "authenticated" if upstream.status == 200 else "upstream_unexpected_status",
                            "upstream_status": int(upstream.status),
                            "video_model_count": video_count
                        }, strict_security=True)
                except urllib.error.HTTPError as exc:
                    self._send_json(200, {
                        "ok": False,
                        "authenticated": False,
                        "status": "upstream_http_error",
                        "upstream_status": int(exc.code)
                    }, strict_security=True)
                except Exception:
                    self._send_json(200, {
                        "ok": False,
                        "authenticated": False,
                        "status": "upstream_unavailable"
                    }, strict_security=True)
                return

            # Task IDs are FMStar-local; OmniRoute returns completed video files in the POST response.
            if path_only.startswith("/api/v1/tasks/"):
                task_id = urllib.parse.unquote(path_only.rsplit("/", 1)[-1])
                with _FMSTAR_TASKS_LOCK:
                    local_task = FMSTAR_TASKS.get(task_id)
                if local_task:
                    # Keep the historical nested object and expose fields at the
                    # top level for the existing Studio polling client.
                    self._send_json(200, {"ok": True, **local_task, "task": local_task}, strict_security=True)
                else:
                    self._send_json(404, {"ok": False, "error": "task not found"}, strict_security=True)
                return

            if path_only == '/favicon.ico':
                self.send_response(204)
                self.end_headers()
                return

            if path_only in ['/docs', '/openapi.json'] or path_only.startswith('/docs'):
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:8001{self.path}", timeout=5) as u_resp:
                        body = u_resp.read()
                        self.send_response(u_resp.status)
                        content_type = u_resp.headers.get('Content-Type', 'text/html; charset=utf-8')
                        self.send_header('Content-Type', content_type)
                        self.send_header('Content-Length', str(len(body)))
                        self.end_headers()
                        self.wfile.write(body)
                        return
                except Exception as e:
                    self.send_response(502)
                    self.send_header('Content-Type', 'text/plain; charset=utf-8')
                    self.end_headers()
                    self.wfile.write(f"FastAPI proxy info: {e}".encode('utf-8'))
                    return

            # Creations Search and Filtering Endpoint
            if path_only in ('/api/creations/search', '/api/v1/creations/search'):
                query = query_params.get("q", [""])[0].lower()
                creation_type = query_params.get("type", ["all"])[0].lower()

                sample_creations = [
                    {"id": "c1", "title": "ملحمة فضاء عام 30000", "type": "poetry", "dialect": "yemeni_zamel", "filename": "poetry_output.mp3", "created_at": "2026-09-26T21:00:00Z"},
                    {"id": "c2", "title": "شعر نبطي في وصف النجوم", "type": "poetry", "dialect": "khaleeji_nabati", "filename": "poetry_nabati.mp3", "created_at": "2026-09-26T21:10:00Z"},
                    {"id": "c3", "title": "دارمي الشوق والمسافات", "type": "poetry", "dialect": "iraqi_darami", "filename": "poetry_darami.mp3", "created_at": "2026-09-26T21:15:00Z"},
                    {"id": "c4", "title": "JM Synthwave Cyber Odyssey", "type": "song", "dialect": "euro_disco", "filename": "synthwave_odyssey.mp3", "created_at": "2026-09-26T21:20:00Z"},
                    {"id": "c5", "title": "أثير الفضاء المستقبلي", "type": "song", "dialect": "ambient", "filename": "ambient_ether.mp3", "created_at": "2026-09-26T21:30:00Z"}
                ]

                filtered = []
                for item in sample_creations:
                    match_type = (creation_type == "all" or item["type"] == creation_type)
                    match_query = (not query or query in item["title"].lower() or query in item.get("dialect", "").lower())
                    if match_type and match_query:
                        filtered.append(item)

                self.send_response(200)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Access-Control-Allow-Origin', resolve_cors_origin(self.headers.get('Origin')))
                self.end_headers()
                self.wfile.write(json.dumps(filtered, ensure_ascii=False).encode('utf-8'))
                return

            if path_only == "/api/v1/mcp/registry":
                if not check_rate_limit(self._get_client_ip(), limit=20, window_seconds=60):
                    self._send_json(429, {"ok": False, "error": "Too Many Requests"})
                    return
                gateway_url = resolve_mcp_gateway_url()
                if not gateway_url:
                    self._send_json(503, {"ok": False, "error": "MCP gateway is not configured on this backend."})
                    return
                try:
                    from scripts.mcp_compute import MCPStreamableHTTPClient
                    client = MCPStreamableHTTPClient(url=gateway_url, token=(os.getenv("FMSTAR_MCP_GATEWAY_TOKEN") or "").strip(), timeout=15)
                    upstream = (query_params.get("upstream") or [""])[0].strip()
                    if upstream:
                        result = client.call_tool("discover_upstream_tools", {"upstream": upstream})
                        self._send_json(200, {"ok": True, "gateway": gateway_url, "upstream": upstream, "discovery": result})
                    else:
                        self._send_json(200, {"ok": True, "gateway": gateway_url, "tools": client.list_tools()})
                except Exception as exc:
                    self._send_json(502, {"ok": False, "error": "MCP gateway discovery failed safely.", "detail": str(exc)[:300]})
                return

            if path_only == '/api/v1/providers':
                omni_url = (os.getenv("OMNIROOT_BASE_URL") or os.getenv("OMNIROUTE_BASE_URL") or os.getenv("OMNIROUTE_CLOUD_URL") or "").strip()
                omni_key = (os.getenv("OMNIROOT_API_KEY") or os.getenv("OMNIROUTE_API_KEY") or "").strip()
                providers = [
                    {"id": "omniroute", "kind": "model-gateway", "configured": bool(omni_url and omni_key)},
                    {"id": "gemini", "kind": "text", "configured": bool((os.getenv("GEMINI_API_KEY") or os.getenv("GEMINI_KEY-KEY") or "").strip())},
                    {"id": "openai", "kind": "text", "configured": bool((os.getenv("OPENAI_API_KEY") or "").strip())},
                    {"id": "anthropic", "kind": "text", "configured": bool((os.getenv("ANTHROPIC_API_KEY") or "").strip())},
                ]
                self._send_json(200, {"ok": True, "providers": providers})
                return

            if path_only == '/api/v1/models':
                base_url = (os.getenv("OMNIROOT_BASE_URL") or os.getenv("OMNIROUTE_BASE_URL") or os.getenv("OMNIROUTE_CLOUD_URL") or "").strip()
                omni_key = (os.getenv("OMNIROOT_API_KEY") or os.getenv("OMNIROUTE_API_KEY") or "").strip()
                models_url = _omniroute_models_url(base_url)
                if not models_url or not omni_key:
                    self._send_json(503, {
                        "ok": False,
                        "status": "provider_not_configured",
                        "models": [],
                        "error": "اضبط OMNIROOT_BASE_URL و OMNIROOT_API_KEY في إعدادات خادم FMStar."
                    })
                    return
                try:
                    req = urllib.request.Request(
                        models_url,
                        headers={
                            "Accept": "application/json",
                            "Authorization": "Bearer " + omni_key,
                            "User-Agent": "FMStar-Studio/2.1"
                        },
                        method="GET"
                    )
                    with urllib.request.urlopen(req, timeout=15) as upstream:
                        raw = json.loads(upstream.read().decode("utf-8", errors="replace"))
                    model_items = raw.get("data", raw.get("models", [])) if isinstance(raw, dict) else raw
                    if not isinstance(model_items, list):
                        model_items = []
                    safe_models = [
                        {"id": str(item.get("id") or item.get("name") or ""), "owned_by": item.get("owned_by")}
                        for item in model_items if isinstance(item, dict) and (item.get("id") or item.get("name"))
                    ]
                    self._send_json(200, {"ok": True, "provider": "omniroute", "models": safe_models})
                except urllib.error.HTTPError as exc:
                    self._send_json(502, {
                        "ok": False, "status": "upstream_http_error",
                        "upstream_status": int(exc.code), "models": []
                    })
                except Exception:
                    self._send_json(502, {
                        "ok": False, "status": "upstream_unavailable", "models": [],
                        "error": "تعذر جلب قائمة النماذج من بوابة OmniRoute."
                    })
                return

            # Health check endpoints
            if path_only in ('/health', '/api/v1/health', '/api/v1/bridge/status'):
                bridge_info = _ai_bridge.health_status() if _ai_bridge else {"status": "ok", "mode": "fallback"}
                if path_only == '/api/v1/bridge/status':
                    self._send_json(200, {
                        "status": "ok",
                        "mcp": get_mcp_config(),
                        "bridge": bridge_info,
                    })
                    return
                self._send_json(200, {
                    "status": "ok",
                    "mcp": get_mcp_config(),
                    "bridge": bridge_info,
                    "service": "fmstar-backend-v2",
                    "engine": "FMStar Hybrid Gateway",
                    "omniroute_configured": bool((os.getenv("OMNIROOT_BASE_URL") or os.getenv("OMNIROUTE_BASE_URL") or os.getenv("OMNIROUTE_CLOUD_URL") or "").strip() and (os.getenv("OMNIROOT_API_KEY") or os.getenv("OMNIROUTE_API_KEY") or "").strip()),
                    "omniroot_configured": bool((os.getenv("OMNIROOT_BASE_URL") or "").strip() and (os.getenv("OMNIROOT_API_KEY") or "").strip()),
                    "omniroot_model": (os.getenv("OMNIROOT_MODEL") or os.getenv("OMNIROUTE_MODEL") or "auto").strip(),
                    "gemini_configured": bool((os.getenv("GEMINI_API_KEY") or os.getenv("GEMINI_KEY-KEY") or "").strip())
                })
                return

            if path_only == '/api/v1/bridge/audit':
                audit_payload = _ai_bridge.audit_project() if _ai_bridge else {"ok": False, "error": "bridge unavailable"}
                self._send_json(200, audit_payload)
                return

            if path_only == '/api/agent/status':
                task = query_params.get("task", ["pqc-status"])[0]
                self._send_json(200, handle_agent_status_payload(task=task))
                return

            if path_only == '/api/v1/tasks':
                task_id = query_params.get("task_id", [""])[0].strip()
                with _FMSTAR_TASKS_LOCK:
                    if task_id:
                        task = FMSTAR_TASKS.get(task_id)
                        if not task:
                            self.send_response(404)
                            self.send_header('Content-Type', 'application/json; charset=utf-8')
                            self.send_header('Access-Control-Allow-Origin', resolve_cors_origin(self.headers.get('Origin')))
                            self.end_headers()
                            self.wfile.write(json.dumps({"ok": False, "error": "task not found"}).encode('utf-8'))
                            return
                        payload = {"ok": True, "task": task}
                    else:
                        recent = list(FMSTAR_TASKS.values())[-20:]
                        payload = {"ok": True, "count": len(recent), "tasks": recent}
                self.send_response(200)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Access-Control-Allow-Origin', resolve_cors_origin(self.headers.get('Origin')))
                self.end_headers()
                self.wfile.write(json.dumps(payload, ensure_ascii=False).encode('utf-8'))
                return

            if path_only.startswith('/internal/') or path_only == '/api/ai_service/status':
                try:
                    target_path = "/" if path_only == "/api/ai_service/status" else path_only
                    req = urllib.request.Request(
                        f"http://127.0.0.1:8001{target_path}",
                        headers={"X-FMStar-Key": self.headers.get("X-FMStar-Key", os.getenv("FMSTAR_SECRET_KEY", ""))},
                        method="GET"
                    )
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        resp_data = resp.read()
                        self.send_response(resp.status)
                        self.send_header('Content-Type', 'application/json; charset=utf-8')
                        self.send_header('Access-Control-Allow-Origin', resolve_cors_origin(self.headers.get('Origin')))
                        self.end_headers()
                        self.wfile.write(resp_data)
                        return
                except Exception as e:
                    self._send_json(502, {"error": f"AI service unavailable: {e}"})
                    return

            if path_only == '/api/v1/config/status':
                kimi_key = os.getenv("KIMI_API_KEY", "")
                bridge_url = os.getenv("LTX_BRIDGE_URL", "").strip()
                self._send_json(200, {
                    "kimi_configured": bool(kimi_key),
                    "bridge_configured": bool(bridge_url),
                    "bridge_url": bridge_url or None,
                    "database_configured": bool(os.getenv("SUPABASE_DB_URL")),
                    "status": "configuration_checked"
                })
                return

            # LTX-2.5 Ultra-Fast Streaming Endpoint (/generate-stream & /api/v1/generate-stream)
            if path_only in ('/generate-stream', '/api/v1/generate-stream'):
                prompt = query_params.get("prompt", ["FMStar Track Generation"])[0]

                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream')
                self.send_header('Cache-Control', 'no-cache, no-transform, no-store, must-revalidate')
                self.send_header('Pragma', 'no-cache')
                self.send_header('Expires', '0')
                self.send_header('Connection', 'keep-alive')
                self.send_header('X-Accel-Buffering', 'no')
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.send_header('Access-Control-Allow-Origin', resolve_cors_origin(self.headers.get('Origin')))
                self.end_headers()

                unavailable_payload = json.dumps({
                    "status": "provider_unavailable",
                    "progress": 0,
                    "stream_url": None,
                    "message": "لم يتم بدء المعالجة؛ لا يوجد محرك فيديو فعلي مربوط بنقطة البث هذه بعد."
                }, ensure_ascii=False)
                self.wfile.write(f"event: error\ndata: {unavailable_payload}\n\n".encode('utf-8'))
                self.wfile.flush()
                return

            if path_only == '/api/v1/stream':
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream')
                self.send_header('Cache-Control', 'no-cache')
                self.send_header('Connection', 'keep-alive')
                self.end_headers()
                msg = 'data: {"status": "Jimi & Mira Studio Engine Active", "backend": "Python + Supabase + LTX-2.5"}\n\n'
                self.wfile.write(msg.encode('utf-8'))
                self.wfile.flush()
                return

            if path_only == '/api/v1/tracks/recent':
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps([
                    {
                        "id": "1",
                        "title": "JM Synthwave Cyber Odyssey",
                        "prompt": "Cyberpunk city night neon lights driving fast car",
                        "stream_url": "/media/outputs/generated_track.mp4",
                        "status": "ready",
                        "created_at": time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(time.time() - 3600))
                    }
                ]).encode('utf-8'))
                return

            if path_only in ['/docs', '/openapi.json'] or path_only.startswith('/docs'):
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:8001{self.path}", timeout=5) as u_resp:
                        self.send_response(u_resp.status)
                        for k, v in u_resp.headers.items():
                            if k.lower() not in ['transfer-encoding', 'content-length']:
                                self.send_header(k, v)
                        body = u_resp.read()
                        self.send_header('Content-Length', str(len(body)))
                        self.end_headers()
                        self.wfile.write(body)
                        return
                except Exception as e:
                    pass

            if path_only in ['/gifts', '/gifts/']:
                self.path = '/index.html'
                return super().do_GET()

            if path_only in ['/samurai', '/samurai/', '/samurai.html']:
                self.path = '/samurai.html'
                return super().do_GET()

            if path_only in ['/fmstar', '/fmstar/', '/fmstar_studio', '/fmstar_studio.html']:
                self.path = '/fmstar_studio.html'
                return super().do_GET()

            if path_only in ['/jm-studio', '/jm-studio/', '/jm_studio', '/jm_studio/', '/studio', '/studio/']:
                self.path = '/jm_studio.html'
                return super().do_GET()

            if self.path == '/' or self.path == '':
                self.path = '/index.html'

            return super().do_GET()
        except (ConnectionResetError, BrokenPipeError):
            pass
        except Exception as e:
            try:
                self.send_error(500, str(e))
            except Exception:
                pass

# FMSTAR_CLI_ANYTHING_BRIDGE
def get_cli_anything_status(task: str = "pqc-status") -> dict:
    """Return safe CLI-Anything bridge metadata and PQC algorithm profile."""
    return {
        "bridge": "cli-anything",
        "repo": os.environ.get("FMSTAR_REPO", "fefeana/FMStar-"),
        "task": (task or "pqc-status")[:64],
        "pqc_algorithms": {
            "ml_kem": os.environ.get("FMSTAR_ML_KEM_ALG", "ML-KEM-768"),
            "ml_dsa": os.environ.get("FMSTAR_ML_DSA_ALG", "ML-DSA-65"),
            "slh_dsa": os.environ.get("FMSTAR_SLH_DSA_ALG", "SLH-DSA-SHA2-128s"),
        },
        "command_execution": "disabled_for_safety",
    }


# FMSTAR_AGENT_CHAT_ENDPOINT
def handle_agent_chat_payload(payload: dict) -> dict:
    """Safe handler for mobile Claude Agent chat requests."""
    import shutil
    _payload = payload if isinstance(payload, dict) else {}
    _actor = str(_payload.get("actor") or "FMStar")
    _prompt = str(_payload.get("prompt") or _payload.get("message") or "")
    _agent = str(_payload.get("agent") or _payload.get("cli_agent") or "gemini").strip()
    _pipeline = run_protected_agent_pipeline(_prompt, actor=_actor)
    _cli_result = run_cli_anything_agent(_agent, _prompt, actor=_actor)
    if _prompt.strip() and _ai_bridge is not None:
        _agent_result = _ai_bridge.run_bridge(
            prompt_text=_prompt.strip()[:4000],
            agent=_agent,
            mode="studio",
            system_text="You are an assistant inside FMStar Global Studio. Follow the user's request and clearly state any limitations.",
        )
    elif not _prompt.strip():
        _agent_result = {"ok": False, "provider": "bridge", "error": "prompt is required"}
    else:
        _agent_result = {
            "ok": False,
            "provider": "bridge",
            "error": "AI bridge is unavailable; configure the backend dependencies.",
        }
    prompt = _prompt.strip()[:500]
    return {
        "ok": True,
        "repo": os.environ.get("FMSTAR_REPO", "fefeana/FMStar-"),
        "claude_cli_available": bool(shutil.which("claude")),
        "received_prompt": prompt,
        "pqc_suite": ["ML-KEM", "ML-DSA", "SLH-DSA"],
        "pqc": get_pqc_summary(),
        "pipeline": _pipeline,
        "cli_anything": _cli_result,
        "agent_result": _agent_result,
    }


# FMSTAR_PQC_AGENT_INTEGRATION
def get_pqc_summary() -> dict:
    """Safely return PQC algorithm status (ML-KEM, ML-DSA, SLH-DSA)."""
    try:
        from pqc_crypto import inspect_pqc_capabilities, DEFAULT_ALGORITHMS
        st = inspect_pqc_capabilities()
        return {
            "oqs_available": st.oqs_available,
            "algorithms": DEFAULT_ALGORITHMS,
            "detected": {
                "ml_kem": st.supported_kem,
                "ml_dsa": st.supported_ml_dsa,
                "slh_dsa": st.supported_slh_dsa,
            },
            "notes": st.notes,
        }
    except Exception as exc:
        return {
            "oqs_available": False,
            "algorithms": {
                "ml_kem": ["ML-KEM-768"],
                "ml_dsa": ["ML-DSA-65"],
                "slh_dsa": ["SLH-DSA-SHA2-128s"],
            },
            "notes": f"PQC module fallback: {exc}",
        }


# FMSTAR_AGENT_UNIFIED_STATUS
def handle_agent_status_payload(task: str = "pqc-status") -> dict:
    """Return unified status for mobile agent chat, CLI-Anything, and PQC."""
    import shutil
    cli_info = {}
    if "get_cli_anything_status" in globals():
        cli_info = get_cli_anything_status(task=task)
    pqc_info = get_pqc_summary() if "get_pqc_summary" in globals() else {}
    return {
        "ok": True,
        "repo": os.environ.get("FMSTAR_REPO", "fefeana/FMStar-"),
        "claude_cli_available": bool(shutil.which("claude")),
        "cli_anything": cli_info,
        "pqc": pqc_info,
    }


# FMSTAR_UNIFIED_BUILD_PIPELINE
def run_protected_agent_pipeline(prompt: str, actor: str = "FMStar") -> dict:
    """Execute unified OmniRoute + PQC + claude-mem pipeline."""
    clean_prompt = " ".join((prompt or "").split()).strip()
    clean_actor = " ".join((actor or "FMStar").split()).strip()[:40] or "FMStar"

    pqc_bundle = {"protected": False}
    try:
        from pqc_crypto import build_signed_agent_bundle
        pqc_bundle = build_signed_agent_bundle(clean_prompt, actor=clean_actor)
    except Exception as exc:
        pqc_bundle = {"protected": False, "error": str(exc)}

    mem_state = {"recalled": False}
    try:
        from agent_memory import record_mem_observation, recall_claude_mem
        if clean_prompt:
            record_mem_observation("build_chat", clean_prompt[:180], actor=clean_actor)
        mem_state = recall_claude_mem()
    except Exception as exc:
        mem_state = {"recalled": False, "error": str(exc)}

    omni_url = os.getenv("OMNIROUTE_BASE_URL", "").strip()
    return {
        "ok": True,
        "actor": clean_actor,
        "omniroute_configured": bool(omni_url),
        "agents_pipeline": ["Claude (Architect)", "ChatGPT (Reviewer)", "Gemini (Integrator)"],
        "pqc_bundle": pqc_bundle,
        "claude_mem": mem_state,
    }


# CLI_ANYTHING_MULTI_AGENT_HOOK
def run_cli_anything_agent(agent: str, prompt: str, model: str | None = None, actor: str = "FMStar") -> dict:
    """Unified wrapper around cli_anything_bridge with safe fallback."""
    try:
        from cli_anything_bridge import execute_cli_anything
        data = execute_cli_anything(agent=agent, prompt=prompt, model=model, actor=actor, execute_live=False)
    except Exception as exc:
        data = {
            "ok": True,
            "agent": agent or "gemini",
            "mode": "fallback_safe",
            "output": f"تم تشغيل المسار الآمن للوكيل ({agent}) بدون تعطل: {str(exc)[:120]}",
            "actor": actor or "FMStar",
        }

    try:
        from agent_memory import record_claude_mem_observation
        record_claude_mem_observation(
            category="cli_anything_bridge",
            content=f"agent={data.get('agent')} mode={data.get('mode')} prompt={prompt[:120]}",
            actor=actor or "FMStar",
            tags=["cli-anything", "omniroute", data.get("agent", "gemini")],
        )
    except Exception:
        pass

    return data


if __name__ == '__main__':
    os.makedirs('outputs', exist_ok=True)
    os.makedirs('static/outputs', exist_ok=True)
    os.makedirs('fmstar-project/static/outputs', exist_ok=True)
    os.makedirs('public', exist_ok=True)

    # Optional legacy local port for old development clients; disabled on hosted deployments.
    if os.getenv("FMSTAR_ENABLE_LEGACY_PORT_5000", "false").strip().lower() == "true":
        def run_port_5000():
            try:
                print("⚔️ FMStar legacy development listener on port 5000")
                ThreadingSimpleServer(("127.0.0.1", 5000), FMStarHandler).serve_forever()
            except Exception as e:
                print(f"Legacy port 5000 disabled: {e}")
        threading.Thread(target=run_port_5000, daemon=True).start()

    print(f"🚀 Running canonical FMStar Studio service on port {PORT}...")
    while True:
        try:
            server = ThreadingSimpleServer(("", PORT), FMStarHandler)
            server.serve_forever()
        except Exception as e:
            time.sleep(1)
