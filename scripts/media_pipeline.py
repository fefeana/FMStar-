"""Bounded FFmpeg image-motion renderer used as an honest local fallback.

This creates a real MP4 from an uploaded still image with a restrained camera move.
It is not generative image-to-video AI and does not synthesize audio.
"""
import base64
import binascii
import json
import os
import re
import shutil
import subprocess
import uuid
from pathlib import Path

_MAX_IMAGE_BYTES = 5 * 1024 * 1024
_DATA_URL_RE = re.compile(r"^data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/=\r\n]+)$")


class MediaPipelineError(RuntimeError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _decode_image_data_url(data_url):
    if not isinstance(data_url, str):
        raise MediaPipelineError("image_required", "A reference image is required.")
    match = _DATA_URL_RE.fullmatch(data_url.strip())
    if not match:
        raise MediaPipelineError("invalid_image", "Use a PNG, JPEG, or WebP image.")
    mime, encoded = match.groups()
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        raise MediaPipelineError("invalid_image", "The uploaded image data is invalid.")
    if not raw or len(raw) > _MAX_IMAGE_BYTES:
        raise MediaPipelineError("image_size_limit", "The image must be smaller than 5 MiB.")
    signatures = {
        "png": raw.startswith(b"\x89PNG\r\n\x1a\n"),
        "jpeg": raw.startswith(b"\xff\xd8\xff"),
        "webp": len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP",
    }
    if not signatures.get(mime, False):
        raise MediaPipelineError("invalid_image", "The image content does not match its declared format.")
    return mime, raw


def render_image_motion_mp4(data_url, prompt="", output_dir=None, duration_seconds=5):
    """Render a portrait MP4 and verify the resulting H.264 video stream."""
    mime, image_bytes = _decode_image_data_url(data_url)
    ffmpeg = shutil.which(os.getenv("FMSTAR_FFMPEG_BIN", "ffmpeg"))
    ffprobe = shutil.which(os.getenv("FMSTAR_FFPROBE_BIN", "ffprobe"))
    if not ffmpeg or not ffprobe:
        raise MediaPipelineError(
            "renderer_unavailable",
            "The local MP4 renderer needs FFmpeg and ffprobe on the media worker.",
        )

    duration = max(3, min(int(duration_seconds), 8))
    frames = duration * 24
    target_dir = Path(output_dir or Path(__file__).resolve().parent.parent / "public" / "generated")
    target_dir.mkdir(parents=True, exist_ok=True)
    job_id = uuid.uuid4().hex
    ext = {"png": ".png", "jpeg": ".jpg", "webp": ".webp"}[mime]
    image_path = target_dir / f".{job_id}{ext}"
    output_path = target_dir / f"{job_id}.mp4"
    image_path.write_bytes(image_bytes)

    video_filter = (
        "scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,"
        f"zoompan=z='min(zoom+0.0009,1.045)':d={frames}:"
        "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        "s=1080x1920:fps=24,format=yuv420p"
    )
    command = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-loop", "1", "-framerate", "24", "-i", str(image_path),
        "-vf", video_filter, "-frames:v", str(frames),
        "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "25",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output_path),
    ]
    try:
        completed = subprocess.run(command, capture_output=True, text=True, timeout=90, check=False)
        if completed.returncode != 0 or not output_path.exists() or output_path.stat().st_size < 1024:
            raise MediaPipelineError("render_failed", "FFmpeg could not render this image into MP4.")
        probe = subprocess.run(
            [
                ffprobe, "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=codec_name,width,height",
                "-show_entries", "format=duration", "-of", "json", str(output_path),
            ],
            capture_output=True, text=True, timeout=15, check=False,
        )
        if probe.returncode != 0:
            raise MediaPipelineError("verification_failed", "The generated MP4 could not be verified.")
        metadata = json.loads(probe.stdout or "{}")
        streams = metadata.get("streams") or []
        if not streams or streams[0].get("codec_name") != "h264":
            raise MediaPipelineError("verification_failed", "The generated file has no valid H.264 video stream.")
        actual_duration = float((metadata.get("format") or {}).get("duration") or 0)
        if actual_duration <= 0:
            raise MediaPipelineError("verification_failed", "The generated MP4 has no valid duration.")
    except subprocess.TimeoutExpired:
        raise MediaPipelineError("render_timeout", "The local MP4 render exceeded its time limit.")
    finally:
        try:
            image_path.unlink(missing_ok=True)
        except OSError:
            pass

    return {
        "ok": True,
        "video_url": f"/public/generated/{job_id}.mp4",
        "duration_seconds": round(actual_duration, 2),
        "width": int(streams[0].get("width") or 1080),
        "height": int(streams[0].get("height") or 1920),
        "renderer": "ffmpeg-still-image-motion",
        "degraded": True,
        "note": (
            "تم إنشاء ملف MP4 فعلي بحركة كاميرا على الصورة. هذا مسار احتياطي محلي؛ "
            "لا يتضمن بعد تحريكاً توليدياً للشخصيات أو صوتاً مولداً بالذكاء الاصطناعي."
        ),
    }
