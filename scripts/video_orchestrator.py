"""Thin client for an optional external FMStar video-render worker.

The worker is intentionally separate from the lightweight Python web process.
It must implement the JSON contract documented in docs/AUDIO_VIDEO_STUDIO.md.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
import urllib.parse
from typing import Any, Dict


def is_video_provider_configured() -> bool:
    return bool((os.getenv("FMSTAR_VIDEO_API_URL") or "").strip())


def submit_video_job(*, prompt: str, production_plan: str = "",
                    reference_image: str = "", audio_plan: Dict[str, Any] | None = None,
                    aspect_ratio: str = "9:16", resolution: str = "1080p") -> Dict[str, Any]:
    endpoint = (os.getenv("FMSTAR_VIDEO_API_URL") or "").strip()
    if not endpoint:
        raise RuntimeError("Video generation worker is not configured.")
    parsed_endpoint = urllib.parse.urlparse(endpoint)
    secure_remote = parsed_endpoint.scheme == "https"
    local_dev = parsed_endpoint.scheme == "http" and parsed_endpoint.hostname in ("localhost", "127.0.0.1", "::1")
    if not (secure_remote or local_dev):
        raise RuntimeError("Video worker endpoint must use HTTPS outside local development.")
    if len(reference_image) > 7 * 1024 * 1024:
        raise ValueError("Reference image payload exceeds 7 MiB.")
    if reference_image:
        import base64
        if not reference_image.startswith(("data:image/png;base64,",
                "data:image/jpeg;base64,", "data:image/webp;base64,")):
            raise ValueError("Reference image must be a PNG, JPEG, or WebP data URL.")
        try:
            encoded = reference_image.split(",", 1)[1]
            decoded = base64.b64decode(encoded, validate=True)
        except Exception as exc:
            raise ValueError("Reference image data is not valid base64.") from exc
        if not decoded or len(decoded) > 5 * 1024 * 1024:
            raise ValueError("Reference image must be non-empty and no larger than 5 MiB.")

    payload = {
        "prompt": prompt,
        "production_plan": production_plan,
        "reference_image": reference_image or None,
        "audio": audio_plan or {},
        "aspect_ratio": aspect_ratio,
        "resolution": resolution,
        "callback_mode": "poll",
    }
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    token = (os.getenv("FMSTAR_VIDEO_API_KEY") or "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(endpoint, data=json.dumps(payload).encode("utf-8"),
                                     headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            raw = response.read(1024 * 1024)
    except urllib.error.HTTPError as exc:
        detail = exc.read(2048).decode("utf-8", "replace")
        raise RuntimeError(f"Video worker returned HTTP {exc.code}: {detail}") from exc
    try:
        result = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise RuntimeError("Video worker returned invalid JSON.") from exc
    if not isinstance(result, dict) or result.get("ok") is not True:
        raise RuntimeError(str(result.get("error") or "Video worker did not accept the job."))
    status = str(result.get("status") or "queued").lower()
    video_url = str(result.get("video_url") or "").strip()
    task_id = str(result.get("task_id") or result.get("id") or "").strip()
    if video_url and not (video_url.startswith("https://") or
            (video_url.startswith("/") and not video_url.startswith("//") and "\\" not in video_url)):
        raise RuntimeError("Video worker returned an unsafe video URL.")
    if status in {"failed", "error", "cancelled", "canceled"}:
        raise RuntimeError(str(result.get("error") or "Video worker reported a failed job."))
    if status in {"completed", "succeeded", "success"} and not video_url:
        raise RuntimeError("Video worker marked the job complete without a video URL.")
    if not video_url and not task_id:
        raise RuntimeError("Video worker accepted the request without a task ID or completed video URL.")
    return {
        "ok": True,
        "status": "completed" if video_url else "queued",
        "task_id": task_id,
        "video_url": video_url or None,
        "provider": str(result.get("provider") or "external-video-worker"),
        "note": str(result.get("note") or ("Video is rendering." if not video_url else "Video is ready.")),
    }
