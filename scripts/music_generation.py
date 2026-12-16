"""Real music generation through OmniRoot's /v1/music/generations endpoint."""
import base64
import json
import os
import urllib.error
import urllib.request


class MusicGenerationError(RuntimeError):
    def __init__(self, code, message, http_status=502):
        super().__init__(message)
        self.code = code
        self.http_status = http_status


def _config():
    base = (os.getenv("OMNIROOT_BASE_URL") or os.getenv("OMNIROUTE_BASE_URL") or "").strip().rstrip("/")
    key = (os.getenv("OMNIROOT_API_KEY") or os.getenv("OMNIROUTE_API_KEY") or "").strip()
    if not base or not key:
        raise MusicGenerationError("omniroot_not_configured", "OmniRoot music gateway is not configured.", 503)
    api = base if base.endswith(("/v1", "/api/v1")) else base + "/v1"
    return api, key


def _request(url, key, payload=None, timeout=180):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Authorization": "Bearer " + key, "Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return json.loads(response.read(16 * 1024 * 1024).decode("utf-8", errors="replace") or "{}"), dict(response.headers.items())
    except urllib.error.HTTPError as exc:
        if exc.code in (400, 401, 403, 404, 409, 422, 429):
            raise MusicGenerationError("upstream_rejected", "OmniRoot rejected the music request (HTTP %s)." % exc.code, exc.code)
        raise MusicGenerationError("upstream_error", "OmniRoot music request failed (HTTP %s)." % exc.code, 502)
    except (TimeoutError, OSError):
        raise MusicGenerationError("upstream_timeout", "OmniRoot did not finish music generation before the gateway timeout.", 504)


def _text(value):
    if isinstance(value, dict):
        return " ".join(_text(k) + " " + _text(v) for k, v in value.items())
    if isinstance(value, (list, tuple, set)):
        return " ".join(_text(v) for v in value)
    return str(value or "").lower()


def _model_from_catalog(api, key):
    configured = (os.getenv("OMNIROOT_MUSIC_MODEL") or os.getenv("OMNIROUTE_MUSIC_MODEL") or "").strip()
    if configured:
        return configured
    catalog, _ = _request(api + "/music/generations", key, timeout=15)
    rows = catalog.get("data") or catalog.get("models") or []
    candidates = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        model_id = str(row.get("id") or row.get("name") or "").strip()
        if not model_id:
            continue
        signals = _text({
            "type": row.get("type"), "modality": row.get("modality"),
            "modalities": row.get("modalities"), "input_modalities": row.get("input_modalities"),
            "output_modalities": row.get("output_modalities"), "endpoints": row.get("supported_endpoints") or row.get("supportedEndpoints"),
            "tasks": row.get("supported_tasks") or row.get("supportedTasks"), "capabilities": row.get("capabilities"),
            "metadata": row.get("metadata"),
        })
        name = model_id.lower()
        if not ("music" in signals or "audio" in signals or any(x in name for x in ("suno", "lyria", "musicgen", "ace-step"))):
            continue
        priority = 100 if "suno" in name else 95 if "lyria" in name else 90 if "musicgen" in name else 85 if "ace-step" in name else 50
        candidates.append((priority, model_id))
    if not candidates:
        raise MusicGenerationError("music_model_unavailable", "No music-generation model is advertised by OmniRoot. Configure an enabled music model there.", 503)
    candidates.sort(key=lambda item: (-item[0], item[1].lower()))
    return candidates[0][1]


def submit_music(prompt, duration=30):
    api, key = _config()
    model = _model_from_catalog(api, key)
    payload = {
        "model": model,
        "prompt": prompt,
        "duration": max(10, min(int(duration), 180)),
    }
    raw, headers = _request(api + "/music/generations", key, payload=payload, timeout=180)
    data = raw.get("data") if isinstance(raw.get("data"), list) else []
    first = data[0] if data and isinstance(data[0], dict) else {}
    audio_url = first.get("url") or first.get("audio_url") or raw.get("audio_url")
    b64 = first.get("b64_json") or first.get("audio_base64")
    audio_format = str(first.get("format") or "mp3").lower().replace("mpeg", "mp3")
    audio_data_url = None
    if b64:
        mime = "audio/wav" if audio_format == "wav" else "audio/mpeg" if audio_format in ("mp3", "mpga") else "audio/" + audio_format
        audio_data_url = "data:%s;base64,%s" % (mime, b64)
    if not audio_url and not audio_data_url:
        raise MusicGenerationError("invalid_music_response", "OmniRoot returned no playable audio file.", 502)
    return {
        "ok": True, "provider": "omniroot", "model": raw.get("model") or model,
        "audio_url": audio_url, "audio_data_url": audio_data_url, "audio_format": audio_format,
        "cost_usd": headers.get("X-OmniRoute-Response-Cost"),
        "preview": "اكتمل توليد الأغنية واللحن عبر OmniRoot."
    }
