"""Real text-to-video and optional image-to-video submission through OmniRoot.

Text-to-video is the default path; a reference image is optional. The gateway
owns provider selection and quota fallback. FMStar never substitutes an
FFmpeg still-image animation for generative video.
"""
import json
import os
import time
import uuid
import urllib.error
import urllib.parse
import urllib.request


class VideoGenerationError(RuntimeError):
    def __init__(self, code, message, http_status=502):
        super().__init__(message)
        self.code = code
        self.http_status = http_status


def _config():
    base = (os.getenv("OMNIROOT_BASE_URL") or os.getenv("OMNIROUTE_BASE_URL") or "").strip().rstrip("/")
    key = (os.getenv("OMNIROOT_API_KEY") or os.getenv("OMNIROUTE_API_KEY") or "").strip()
    if not base or not key:
        raise VideoGenerationError("omniroot_not_configured", "OmniRoot video gateway is not configured.", 503)
    if base.endswith("/v1"):
        api = base
    elif base.endswith("/api/v1"):
        api = base
    else:
        api = base + "/v1"
    return api, key


def _request(url, key, method="GET", payload=None, timeout=25, request_id=None, operation="request"):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Authorization": "Bearer " + key, "Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if request_id:
        headers["Idempotency-Key"] = request_id
        headers["X-Request-Id"] = request_id
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw = response.read(8 * 1024 * 1024)
            parsed = json.loads(raw.decode("utf-8", errors="replace") or "{}")
            return parsed, dict(response.headers.items())
    except urllib.error.HTTPError as exc:
        detail = exc.read(2048).decode("utf-8", errors="replace")
        # Do not retry quota/validation errors blindly: OmniRoute is responsible
        # for selecting/falling back to eligible providers.
        if exc.code in (400, 401, 403, 404, 409, 422, 429):
            raise VideoGenerationError("upstream_rejected", "OmniRoot rejected the video request (HTTP %s)." % exc.code, exc.code)
        raise VideoGenerationError("upstream_error", "OmniRoot video request failed (HTTP %s)." % exc.code, 502)
    except (TimeoutError, OSError) as exc:
        # Submission timeout is ambiguous: do not submit again and risk duplicate billing.
        raise VideoGenerationError("upstream_timeout", "OmniRoot timed out during %s. The request was not retried to avoid duplicate generation." % operation, 504)


def _catalog_text(value):
    """Flatten model metadata without assuming one OmniRoute catalog schema."""
    if isinstance(value, dict):
        return " ".join(_catalog_text(k) + " " + _catalog_text(v) for k, v in value.items())
    if isinstance(value, (list, tuple, set)):
        return " ".join(_catalog_text(item) for item in value)
    return str(value or "").lower()


def _model_from_catalog(api, key):
    configured = (os.getenv("OMNIROOT_VIDEO_MODEL") or os.getenv("OMNIROUTE_VIDEO_MODEL") or "").strip()
    if configured:
        return configured

    catalog, _ = _request(api + "/models", key, timeout=20, operation="video model catalog lookup")
    rows = catalog.get("data") or catalog.get("models") or []
    candidates = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        model_id = str(row.get("id") or row.get("name") or "").strip()
        if not model_id:
            continue
        meta = row.get("metadata") or {}
        signals = _catalog_text({
            "type": row.get("type"),
            "modality": row.get("modality"),
            "modalities": row.get("modalities"),
            "input_modalities": row.get("input_modalities") or row.get("inputModalities"),
            "output_modalities": row.get("output_modalities") or row.get("outputModalities"),
            "supported_endpoints": row.get("supportedEndpoints") or row.get("supported_endpoints"),
            "supported_tasks": row.get("supported_tasks") or row.get("supportedTasks"),
            "capabilities": row.get("capabilities"),
            "metadata": meta,
        })
        model_name = model_id.lower()
        video_capable = (
            "video" in signals
            or row.get("type") == "video"
            or row.get("modality") == "video"
            or any(token in model_name for token in ("seedance", "veo", "video-generation", "video_gen"))
        )
        if not video_capable:
            continue

        # Prefer dedicated video generators; let OmniRoute handle provider/quota
        # fallback among the remaining advertised video-capable models.
        if "seedance" in model_name:
            priority = 100
        elif "veo" in model_name:
            priority = 90
        elif "gemini" in model_name and any(token in model_name for token in ("omni", "video")):
            priority = 85
        else:
            priority = 50
        candidates.append((priority, model_id))

    if candidates:
        candidates.sort(key=lambda item: (-item[0], item[1].lower()))
        return candidates[0][1]
    raise VideoGenerationError("video_model_unavailable", "No video-capable model was advertised by OmniRoot. Enable a video provider in OmniRoot or set OMNIROOT_VIDEO_MODEL.", 503)


def _extract_result(raw):
    """Normalize OmniRoute video task envelopes and common provider result shapes."""
    if not isinstance(raw, dict):
        raise VideoGenerationError("invalid_upstream_response", "OmniRoot returned an invalid video response.", 502)

    queue = [(raw, 0)]
    seen = set()
    task_id = None
    fallback_id = None
    video_url = None
    status = None
    fallback_status = None
    model = None
    error = None
    lifecycle = {
        "queued", "pending", "processing", "running", "in_progress",
        "completed", "succeeded", "success", "failed", "error",
        "cancelled", "canceled"
    }
    url_keys = ("video_url", "url", "urls", "output_url", "download_url")

    while queue:
        current, depth = queue.pop(0)
        if not isinstance(current, dict) or id(current) in seen:
            continue
        seen.add(id(current))

        # Prefer explicit task identifiers over generic object IDs.
        task_id = task_id or current.get("task_id") or current.get("taskId")
        if not fallback_id:
            fallback_id = current.get("id")

        current_status = current.get("status") or current.get("task_status") or current.get("state")
        if current_status:
            normalized = str(current_status).strip().lower()
            if normalized in lifecycle:
                status = normalized
            elif fallback_status is None:
                fallback_status = normalized

        model = model or current.get("model")
        error = error or current.get("error") or current.get("message")

        for key in url_keys:
            value = current.get(key)
            if isinstance(value, str) and value.strip().startswith(("https://", "http://")):
                video_url = value.strip()
                break
            if isinstance(value, list):
                for item in value:
                    if isinstance(item, str) and item.strip().startswith(("https://", "http://")):
                        video_url = item.strip()
                        break
                    if isinstance(item, dict):
                        candidate = item.get("video_url") or item.get("url") or item.get("download_url")
                        if isinstance(candidate, str) and candidate.strip().startswith(("https://", "http://")):
                            video_url = candidate.strip()
                            break
                if video_url:
                    break

        # Some gateways place a URL string directly in output/result.
        if not video_url:
            for key in ("output", "result"):
                value = current.get(key)
                if isinstance(value, str) and value.strip().startswith(("https://", "http://")):
                    video_url = value.strip()
                    break

        for key in ("data", "result", "output", "artifacts", "results", "videos", "urls"):
            value = current.get(key)
            if isinstance(value, dict):
                queue.append((value, depth + 1))
            elif isinstance(value, list):
                queue.extend((item, depth + 1) for item in value if isinstance(item, dict))


    task_id = task_id or fallback_id
    status = status or fallback_status or ("completed" if video_url else "queued")
    return task_id, video_url, status, {"model": model, "error": error}


def submit_text_to_video(prompt, duration=5, aspect_ratio="9:16"):
    """Generate a video directly from a text prompt; no source image is required."""
    api, key = _config()
    model = _model_from_catalog(api, key)
    request_id = str(uuid.uuid4())
    payload = {
        "model": model,
        "prompt": prompt,
        "duration": max(3, min(int(duration), 10)),
        "aspect_ratio": aspect_ratio,
    }
    raw, headers = _request(
        api + "/videos/generations", key, method="POST",
        payload=payload, timeout=60, request_id=request_id, operation="video submission"
    )
    task_id, video_url, status, data = _extract_result(raw)
    if not task_id and not video_url:
        raise VideoGenerationError(
            "invalid_upstream_response",
            "OmniRoot accepted no identifiable text-to-video task and returned no video URL.", 502
        )
    return {
        "ok": True,
        "provider": "omniroot",
        "model": data.get("model") or model,
        "task_id": str(task_id) if task_id else None,
        "status": status,
        "video_url": video_url,
        "request_id": headers.get("X-OmniRoute-Request-Id") or request_id,
        "cost_usd": headers.get("X-OmniRoute-Response-Cost"),
        "provider_name": headers.get("X-OmniRoute-Provider"),
        "note": "تم إرسال وصف الفيديو مباشرة إلى OmniRoot لتوليده من النص." if not video_url else "اكتمل توليد الفيديو من الوصف عبر OmniRoot."
    }


def submit_image_to_video(prompt, image_data_url, duration=5, aspect_ratio="9:16"):
    if not isinstance(image_data_url, str) or not image_data_url.startswith("data:image/"):
        raise VideoGenerationError("image_required", "A valid image data URL is required.", 400)
    if len(image_data_url) > 7 * 1024 * 1024:
        raise VideoGenerationError("image_too_large", "Reference image exceeds the supported upload size.", 413)
    api, key = _config()
    model = _model_from_catalog(api, key)
    request_id = str(uuid.uuid4())
    image_field = (os.getenv("OMNIROOT_VIDEO_IMAGE_FIELD") or "image").strip()
    payload = {"model": model, "prompt": prompt, "duration": max(3, min(int(duration), 10)), "aspect_ratio": aspect_ratio}
    payload[image_field] = image_data_url
    raw, headers = _request(api + "/videos/generations", key, method="POST", payload=payload, timeout=60, request_id=request_id, operation="image-to-video submission")
    task_id, video_url, status, data = _extract_result(raw)
    if not task_id and not video_url:
        raise VideoGenerationError("invalid_upstream_response", "OmniRoot accepted no identifiable video task and returned no video URL.", 502)
    return {
        "ok": True,
        "provider": "omniroot",
        "model": data.get("model") or model,
        "task_id": str(task_id) if task_id else None,
        "status": status,
        "video_url": video_url,
        "request_id": headers.get("X-OmniRoute-Request-Id") or request_id,
        "cost_usd": headers.get("X-OmniRoute-Response-Cost"),
        "provider_name": headers.get("X-OmniRoute-Provider"),
        "note": "تم إرسال الصورة والوصف إلى OmniRoot لاختيار محرك فيديو مؤهل." if not video_url else "اكتمل توليد الفيديو عبر OmniRoot."
    }


def retrieve_video_task(task_id):
    if not task_id or len(str(task_id)) > 200 or "/" in str(task_id):
        raise VideoGenerationError("invalid_task_id", "Invalid video task identifier.", 400)
    api, key = _config()
    encoded = urllib.parse.quote(str(task_id), safe="")
    try:
        raw, headers = _request(api + "/videos/" + encoded, key, timeout=30, operation="video task polling")
    except VideoGenerationError as exc:
        if "HTTP 404" not in str(exc):
            raise
        raw, headers = _request(api + "/tasks/" + encoded, key, timeout=30, operation="video task polling fallback")
    returned_id, video_url, status, data = _extract_result(raw)
    return {
        "ok": True,
        "task_id": str(returned_id or task_id),
        "status": status,
        "video_url": video_url,
        "model": data.get("model"),
        "error": data.get("error"),
        "cost_usd": headers.get("X-OmniRoute-Response-Cost"),
        "provider": headers.get("X-OmniRoute-Provider") or "omniroot",
    }
