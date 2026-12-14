"""Optional audio-provider adapters for FMStar Audio Studio.

VibeVoice is treated as a speech/TTS engine only. It is not advertised as a
singing or music-generation model. The configured URL must point to an
FMStar-compatible inference wrapper that returns raw audio bytes.
"""
from __future__ import annotations

import os
import uuid
from pathlib import Path
from typing import Any, Dict
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name, default) or "").strip()


def get_audio_provider_status() -> Dict[str, Any]:
    vibevoice_url = _env("VIBEVOICE_BASE_URL")
    return {
        "ok": True,
        "section": "FMStar Audio Studio",
        "providers": {
            "speech": {
                "vibevoice": {
                    "configured": bool(vibevoice_url),
                    "role": "speech_tts",
                    "model": _env("VIBEVOICE_MODEL", "vibevoice-realtime-0.5b"),
                    "languages": ["en", "de", "fr", "it", "ja", "ko", "nl", "pl", "pt", "es"],
                    "arabic_supported": False,
                    "note": "Experimental multilingual voices; validate quality per language. Not a singing model.",
                },
                "elevenlabs": {"configured": bool(_env("ELEVENLABS_API_KEY")), "role": "speech_tts"},
            },
            "music": {"configured": bool(_env("FMSTAR_MUSIC_API_URL")), "role": "music_generation"},
            "sound_effects": {"configured": bool(_env("FMSTAR_SFX_API_URL")), "role": "sound_effect_generation"},
            "video": {"configured": bool(_env("FMSTAR_VIDEO_API_URL")), "role": "video_generation"},
        },
    }


def generate_vibevoice_speech(text: str, voice: str = "", language: str = "", output_dir: str | Path | None = None) -> Dict[str, Any]:
    clean_text = str(text or "").strip()
    if not clean_text:
        raise ValueError("text is required")
    if len(clean_text) > 12000:
        raise ValueError("text exceeds the 12000 character limit")

    configured_url = _env("VIBEVOICE_BASE_URL")
    if not configured_url:
        raise RuntimeError("VibeVoice provider is not configured; set VIBEVOICE_BASE_URL.")
    if not (configured_url.startswith("https://") or configured_url.startswith("http://localhost")
            or configured_url.startswith("http://127.0.0.1")):
        raise RuntimeError("VIBEVOICE_BASE_URL must use HTTPS (HTTP is allowed only for localhost).")
    base_url = configured_url.rstrip("/") + "/"
    parsed_base = urlparse(base_url)
    if parsed_base.scheme != "https" and parsed_base.hostname not in ("localhost", "127.0.0.1", "::1"):
        raise RuntimeError("VibeVoice endpoint must use HTTPS outside local development.")
    endpoint = _env("VIBEVOICE_TTS_PATH", "/v1/audio/speech").strip()
    endpoint = endpoint.lstrip("/")
    url = urljoin(base_url, endpoint)
    payload = {
        "model": _env("VIBEVOICE_MODEL", "vibevoice-realtime-0.5b"),
        "input": clean_text,
        "voice": str(voice or _env("VIBEVOICE_DEFAULT_VOICE", "default"))[:120],
        "language": str(language or _env("VIBEVOICE_DEFAULT_LANGUAGE", "en"))[:16],
        "response_format": "mp3",
    }
    import json
    headers = {"Content-Type": "application/json", "Accept": "audio/mpeg, audio/wav, audio/ogg"}
    api_key = _env("VIBEVOICE_API_KEY")
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    request = Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    with urlopen(request, timeout=60) as response:
        content_type = (response.headers.get("Content-Type") or "").split(";")[0].lower()
        audio_bytes = response.read(20 * 1024 * 1024 + 1)
    if content_type not in {"audio/mpeg", "audio/mp3", "audio/wav", "audio/ogg", "audio/mp4"}:
        raise RuntimeError("VibeVoice wrapper did not return an audio MIME type.")
    if len(audio_bytes) < 256 or len(audio_bytes) > 20 * 1024 * 1024:
        raise RuntimeError("VibeVoice returned an empty or oversized audio response.")

    suffix = {"audio/mpeg": ".mp3", "audio/mp3": ".mp3", "audio/wav": ".wav",
              "audio/ogg": ".ogg", "audio/mp4": ".m4a"}[content_type]
    root = Path(output_dir or Path(__file__).resolve().parent.parent / "public" / "generated")
    root.mkdir(parents=True, exist_ok=True)
    filename = f"vibevoice-{uuid.uuid4().hex[:12]}{suffix}"
    (root / filename).write_bytes(audio_bytes)
    return {"ok": True, "provider": "microsoft-vibevoice", "audio_file": filename,
            "audio_url": f"/public/generated/{filename}", "content_type": content_type,
            "bytes": len(audio_bytes)}
