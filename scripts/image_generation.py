"""Text-to-image generation through the configured OmniRoute gateway."""
import json
import os
import urllib.error
import urllib.request


class ImageGenerationError(RuntimeError):
    def __init__(self, code, message, http_status=502):
        super().__init__(message)
        self.code = code
        self.http_status = http_status


def _config():
    base = (os.getenv("OMNIROOT_BASE_URL") or os.getenv("OMNIROUTE_BASE_URL") or "").strip().rstrip("/")
    key = (os.getenv("OMNIROOT_API_KEY") or os.getenv("OMNIROUTE_API_KEY") or "").strip()
    if not base or not key:
        raise ImageGenerationError("omniroot_not_configured", "OmniRoot image gateway is not configured.", 503)
    return (base if base.endswith(("/v1", "/api/v1")) else base + "/v1"), key


def _request(url, key, payload=None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url, data=data, method="POST",
        headers={"Authorization": "Bearer " + key, "Accept": "application/json", "Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as response:
            return json.loads(response.read(8 * 1024 * 1024).decode("utf-8", errors="replace") or "{}"), dict(response.headers.items())
    except urllib.error.HTTPError as exc:
        if exc.code in (400, 401, 403, 404, 409, 422, 429):
            raise ImageGenerationError("upstream_rejected", "OmniRoot rejected the image request (HTTP %s)." % exc.code, exc.code)
        raise ImageGenerationError("upstream_error", "OmniRoot image request failed (HTTP %s)." % exc.code, 502)
    except (TimeoutError, OSError):
        raise ImageGenerationError("upstream_timeout", "OmniRoot image request timed out; it was not automatically resubmitted.", 504)


def _image_model(api, key):
    configured = (os.getenv("OMNIROOT_IMAGE_MODEL") or os.getenv("OMNIROUTE_IMAGE_MODEL") or "").strip()
    if configured:
        return configured
    req = urllib.request.Request(api + "/models", headers={"Authorization": "Bearer " + key, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            catalog = json.loads(response.read(4 * 1024 * 1024).decode("utf-8", errors="replace") or "{}")
    except Exception:
        raise ImageGenerationError("image_model_unavailable", "OmniRoot could not provide its image model catalog.", 503)
    rows = catalog.get("data") or catalog.get("models") or []
    for row in rows:
        if not isinstance(row, dict):
            continue
        meta = row.get("metadata") or {}
        values = []
        for key_name in ("supportedEndpoints", "supported_endpoints", "output_modalities", "outputModalities", "capabilities"):
            value = row.get(key_name, meta.get(key_name, []))
            values.extend(value if isinstance(value, list) else [value])
        capability_text = " ".join(str(value) for value in values).lower()
        model_id = str(row.get("id") or row.get("name") or "").strip()
        if model_id and ("image" in capability_text or row.get("type") == "image" or row.get("modality") == "image"):
            return model_id
    raise ImageGenerationError("image_model_unavailable", "No image-capable model was advertised by OmniRoot.", 503)


def submit_text_to_image(prompt):
    api, key = _config()
    model = _image_model(api, key)
    payload = {"model": model, "prompt": prompt, "n": 1, "size": "1024x1024"}
    raw, headers = _request(api + "/images/generations", key, payload)
    data = raw.get("data") or raw.get("images") or []
    if isinstance(data, dict):
        data = [data]
    first = data[0] if data and isinstance(data[0], dict) else {}
    image_url = first.get("url") or first.get("image_url") or first.get("output_url")
    if not image_url and first.get("b64_json"):
        image_url = "data:image/png;base64," + first["b64_json"]
    if not image_url:
        raise ImageGenerationError("invalid_image_response", "OmniRoot returned no image URL or image data.", 502)
    return {
        "image_url": image_url,
        "model": raw.get("model") or model or None,
        "provider": headers.get("X-OmniRoute-Provider") or "omniroot",
        "cost_usd": headers.get("X-OmniRoute-Response-Cost"),
        "note": "اكتمل توليد الصورة عبر OmniRoot."
    }
