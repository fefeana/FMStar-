"""Real text-to-video and optional image-to-video submission through OmniRoot.

Text-to-video is the default path; a reference image is optional. The gateway
owns provider selection and quota fallback. FMStar never substitutes an
FFmpeg still-image animation for generative video.
"""
import json
import os
import re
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
        parsed_url = urllib.parse.urlsplit(url)
        safe_path = parsed_url.path or "/"
        # Only expose a short upstream error code/message; never echo headers,
        # request payloads, URLs with query strings, or credentials.
        safe_detail = ""
        try:
            body = json.loads(detail) if detail else {}
            error = body.get("error", {}) if isinstance(body, dict) else {}
            candidates = []
            if isinstance(error, dict):
                candidates.extend([error.get("code"), error.get("message")])
            elif isinstance(error, str):
                candidates.append(error)
            if isinstance(body, dict):
                candidates.extend([body.get("code"), body.get("message"), body.get("detail")])
            safe_detail = next(
                (str(value).strip() for value in candidates
                 if isinstance(value, str) and value.strip()),
                "",
            )[:180]
            safe_detail = re.sub(r"(?i)(bearer\\s+)[^\\s,;]+", r"\\1[REDACTED]", safe_detail)
            safe_detail = re.sub(r"(?i)(api[_ -]?key[\\\"' :=]+)[^\\s,;\\\"']+", r"\\1[REDACTED]", safe_detail)
        except (ValueError, TypeError):
            safe_detail = ""
        diagnostic = "%s %s (operation=%s, HTTP %s)" % (
            method, safe_path, operation, exc.code
        )
        if safe_detail:
            diagnostic += ": " + safe_detail
        # Do not retry quota/validation errors blindly: OmniRoute is responsible
        # for selecting/falling back to eligible providers.
        if exc.code in (400, 401, 403, 404, 409, 422, 429):
            raise VideoGenerationError(
                "upstream_rejected",
                "OmniRoot rejected the request at %s." % diagnostic,
                exc.code,
            )
        raise VideoGenerationError(
            "upstream_error",
            "OmniRoot request failed at %s." % diagnostic,
            502,
        )
    except (TimeoutError, OSError) as exc:
        # Submission timeout is ambiguous: do not submit again and risk duplicate billing.
        raise VideoGenerationError("upstream_timeout", "OmniRoot timed out during %s. The request was not retried to avoid duplicate generation." % operation, 504)


def _gateway_root(api):
    if api.endswith("/api/v1"):
        return api[:-7]
    if api.endswith("/v1"):
        return api[:-3]
    return api.rstrip("/")


def _video_catalog_entries(api, key):
    catalog, _ = _request(
        api + "/videos/generations",
        key,
        timeout=25,
        operation="video model discovery",
    )
    entries = catalog.get("data", []) if isinstance(catalog, dict) else []
    return [
        entry for entry in entries
        if isinstance(entry, dict)
        and isinstance(entry.get("id"), str)
        and entry.get("id").strip()
        and entry.get("type") == "video"
        and entry.get("owned_by") != "combo"
    ]


def _combo_model_target(entry):
    if isinstance(entry, str):
        return entry.strip(), None
    if not isinstance(entry, dict):
        return None, None

    kind = entry.get("kind")
    if kind == "combo-ref":
        name = entry.get("comboName")
        return (None, name.strip()) if isinstance(name, str) and name.strip() else (None, None)
    if kind == "provider-wildcard":
        provider = entry.get("providerId") or entry.get("provider")
        pattern = entry.get("modelPattern") or "*"
        if isinstance(provider, str) and provider.strip() and isinstance(pattern, str):
            return provider.strip() + "/" + pattern.strip(), None
        return None, None

    model = entry.get("model")
    provider = entry.get("providerId") or entry.get("provider")
    if not isinstance(model, str) or not model.strip():
        return None, None
    model = model.strip()
    if "/" not in model and isinstance(provider, str) and provider.strip():
        model = provider.strip() + "/" + model
    return model, None


def _combo_video_target_count(combo, combos_by_name, video_ids, visiting=None):
    visiting = set() if visiting is None else visiting
    name = combo.get("name")
    if isinstance(name, str):
        if name in visiting:
            return 0
        visiting.add(name)

    targets = combo.get("models", [])
    if not isinstance(targets, list):
        return 0

    count = 0
    for entry in targets:
        model_target, combo_ref = _combo_model_target(entry)
        if combo_ref:
            nested = combos_by_name.get(combo_ref)
            if nested:
                count += _combo_video_target_count(nested, combos_by_name, video_ids, visiting.copy())
            continue
        if not model_target:
            continue
        if model_target in video_ids:
            count += 1
            continue
        if "*" in model_target:
            pattern = "^" + re.escape(model_target).replace(r"\*", ".*") + "$"
            try:
                count += sum(1 for candidate in video_ids if re.match(pattern, candidate))
            except re.error:
                pass
    return count


def _video_route_model(api=None, key=None):
    """Resolve an explicit video Combo or discover one from OmniRoute's real catalogs.

    /v1/videos/generations lists provider models, not saved Combos. Saved Combos
    live behind /api/combos and are dispatched by name by OmniRoute's video route.
    """
    configured = (
        os.getenv("OMNIROOT_VIDEO_COMBO")
        or os.getenv("OMNIROUTE_VIDEO_COMBO")
        or os.getenv("OMNIROOT_VIDEO_MODEL")
        or os.getenv("OMNIROUTE_VIDEO_MODEL")
        or ""
    ).strip()
    if configured:
        return configured

    if not api or not key:
        api, key = _config()

    video_entries = _video_catalog_entries(api, key)
    video_ids = set()
    for entry in video_entries:
        model_id = entry.get("id", "").strip()
        owner = entry.get("owned_by")
        video_ids.add(model_id)
        if isinstance(owner, str) and owner.strip() and "/" not in model_id:
            video_ids.add(owner.strip() + "/" + model_id)

    # Management-scoped keys can read the saved Combo definitions. This is the
    # authoritative way to match a Combo's targets to active video-capable models.
    root = _gateway_root(api)
    try:
        combo_payload, _ = _request(
            root + "/api/combos?limit=100&offset=0",
            key,
            timeout=20,
            operation="video Combo discovery",
        )
        combos = combo_payload.get("combos", []) if isinstance(combo_payload, dict) else []
        if isinstance(combos, list):
            combos_by_name = {
                combo.get("name"): combo
                for combo in combos
                if isinstance(combo, dict)
                and isinstance(combo.get("name"), str)
                and combo.get("name").strip()
                and combo.get("isActive") is not False
                and combo.get("isHidden") is not True
            }
            candidate_counts = {
                name: _combo_video_target_count(combo, combos_by_name, video_ids)
                for name, combo in combos_by_name.items()
            }
            # OmniRoute's video Combo executor fans out to every video-capable
            # target concurrently. Auto-selecting a multi-target Combo could
            # trigger multiple billable generations for one FMStar click.
            single_target = [name for name, count in candidate_counts.items() if count == 1]
            if single_target:
                single_target.sort(key=lambda name: (0 if "video" in name.lower() else 1, name.lower()))
                return single_target[0]
            if any(count > 1 for count in candidate_counts.values()):
                raise VideoGenerationError(
                    "multi_target_video_combo_requires_review",
                    "OmniRoute has multi-target video Combos, but it executes their targets concurrently. To avoid duplicate charges, configure OMNIROOT_VIDEO_COMBO only after reviewing the Combo's target count and cost.",
                    503,
                )
    except VideoGenerationError as exc:
        if exc.code == "multi_target_video_combo_requires_review":
            raise

    raise VideoGenerationError(
        "no_video_route_available",
        "No safe single-target OmniRoute video Combo could be discovered. The server key needs manage scope to inspect Combos, or set OMNIROOT_VIDEO_COMBO to the exact name of a reviewed single-target video Combo.",
        503,
    )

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


def _submit_video_request(api, key, payload, request_id, model, operation, note):
    raw, headers = _request(
        api + "/videos/generations",
        key,
        method="POST",
        payload=payload,
        timeout=60,
        request_id=request_id,
        operation=operation,
    )
    _task_id, video_url, _status, data = _extract_result(raw)
    # OmniRoute owns provider-side submit/poll/fallback and returns a completed
    # OpenAI-style media result (data[0].url). It does not expose a generic
    # /v1/videos/{task_id} polling API to FMStar.
    if not video_url:
        raise VideoGenerationError(
            "video_result_missing",
            "OmniRoute returned no completed video URL. The generation request was not retried; check the OmniRoute video provider/Combo result.",
            502,
        )
    return {
        "ok": True,
        "provider": "omniroot",
        "model": data.get("model") or model,
        "task_id": None,
        "status": "completed",
        "video_url": video_url,
        "request_id": headers.get("X-OmniRoute-Request-Id") or request_id,
        "cost_usd": headers.get("X-OmniRoute-Response-Cost"),
        "provider_name": headers.get("X-OmniRoute-Provider"),
        "note": note,
    }


def submit_text_to_video(prompt, duration=5, aspect_ratio="9:16"):
    """Generate a completed video from a text prompt through OmniRoute."""
    api, key = _config()
    model = _video_route_model(api, key)
    request_id = str(uuid.uuid4())
    payload = {
        "model": model,
        "prompt": prompt,
        "duration": max(3, min(int(duration), 10)),
        "aspect_ratio": aspect_ratio,
    }
    return _submit_video_request(
        api, key, payload, request_id, model, "video submission",
        "اكتمل توليد الفيديو من الوصف عبر OmniRoot.",
    )


def submit_image_to_video(prompt, image_data_url, duration=5, aspect_ratio="9:16"):
    if not isinstance(image_data_url, str) or not image_data_url.startswith("data:image/"):
        raise VideoGenerationError("image_required", "A valid image data URL is required.", 400)
    if len(image_data_url) > 7 * 1024 * 1024:
        raise VideoGenerationError("image_too_large", "Reference image exceeds the supported upload size.", 413)
    api, key = _config()
    model = _video_route_model(api, key)
    request_id = str(uuid.uuid4())
    image_field = (os.getenv("OMNIROOT_VIDEO_IMAGE_FIELD") or "image").strip()
    payload = {
        "model": model,
        "prompt": prompt,
        "duration": max(3, min(int(duration), 10)),
        "aspect_ratio": aspect_ratio,
    }
    payload[image_field] = image_data_url
    return _submit_video_request(
        api, key, payload, request_id, model, "image-to-video submission",
        "اكتمل توليد الفيديو من الصورة والوصف عبر OmniRoot.",
    )


def retrieve_video_task(task_id):
    """Legacy compatibility guard: OmniRoute returns the completed video in POST."""
    raise VideoGenerationError(
        "video_task_polling_not_supported",
        "OmniRoute returns completed video files in the generation response; generic task polling is not available on this route.",
        410,
    )
