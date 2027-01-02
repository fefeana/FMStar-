"""Queued, single-film production pipeline for FMStar.

The Render web process consumes durable Supabase jobs, calls OmniRoute serially
for every scene and one music track, then FFmpeg-muxes a verified MP4 and
uploads it to Supabase Storage. It never selects a provider or retries a billable
generation call on its own.
"""
from __future__ import annotations

import base64
import json
import os
import re
import secrets
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse

import requests

_TABLE = "fmstar_film_jobs"
_LOCK = threading.Lock()
_STARTED = False
_MAX_SCENES = 12
_MAX_DOWNLOAD_BYTES = 300 * 1024 * 1024
_SESSION = requests.Session()


class FilmPipelineError(RuntimeError):
    pass


def _config() -> dict[str, str]:
    return {
        "supabase_url": os.getenv("SUPABASE_URL", "").rstrip("/"),
        "supabase_key": os.getenv("SUPABASE_SERVICE_KEY", "").strip(),
        "omni_url": (os.getenv("OMNIROUTE_BASE_URL") or os.getenv("OMNIROUTE_URL") or "").rstrip("/").removesuffix("/v1"),
        "omni_key": os.getenv("OMNIROUTE_API_KEY", "").strip(),
        "music_model": os.getenv("OMNIROUTE_MUSIC_MODEL", "").strip(),
        "video_model": os.getenv("OMNIROUTE_VIDEO_MODEL", "").strip(),
        "bucket": os.getenv("SUPABASE_FILM_BUCKET", "fmstar-videos").strip(),
    }


def validate_film_plan(plan: Any) -> list[dict[str, Any]]:
    if not isinstance(plan, dict):
        raise FilmPipelineError("A valid creative plan is required.")
    scenes = plan.get("plan", {}).get("scenes") if isinstance(plan.get("plan"), dict) else plan.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        raise FilmPipelineError("The creative plan has no scenes.")
    if len(scenes) > _MAX_SCENES:
        raise FilmPipelineError(f"A film can contain at most {_MAX_SCENES} scenes per render job.")
    cleaned = []
    for index, scene in enumerate(scenes, start=1):
        if not isinstance(scene, dict):
            raise FilmPipelineError(f"Scene {index} is invalid.")
        visual = str(scene.get("visual_description") or scene.get("action") or "").strip()
        if not visual:
            raise FilmPipelineError(f"Scene {index} is missing its visual description.")
        try:
            duration = int(float(scene.get("duration_seconds", 6)))
        except (TypeError, ValueError):
            duration = 6
        duration = max(3, min(15, duration))
        cleaned.append({**scene, "scene_number": index, "duration_seconds": duration})
    return cleaned


def extract_media_url(payload: Any, kind: str) -> str | None:
    if not isinstance(payload, dict):
        return None
    first = payload.get("data", [{}])
    if isinstance(first, list):
        first = first[0] if first else {}
    if not isinstance(first, dict):
        first = {}
    keys = ("url", "video_url", "output_url") if kind == "video" else ("url", "audio_url", "output_url")
    for source in (first, payload):
        for key in keys:
            value = source.get(key)
            if isinstance(value, str) and urlparse(value).scheme == "https":
                return value
    return None


def build_ffmpeg_mux_command(ffmpeg: str, concat_file: str, music_file: str, output_file: str) -> list[str]:
    return [
        ffmpeg, "-hide_banner", "-y",
        "-f", "concat", "-safe", "0", "-i", concat_file,
        "-stream_loop", "-1", "-i", music_file,
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-pix_fmt", "yuv420p", "-r", "30",
        "-c:a", "aac", "-b:a", "192k",
        "-shortest", "-movflags", "+faststart",
        output_file,
    ]


def _rest(method: str, path: str, *, json_body: Any = None, headers: dict[str, str] | None = None) -> Any:
    cfg = _config()
    if not cfg["supabase_url"] or not cfg["supabase_key"]:
        raise FilmPipelineError("Render service needs SUPABASE_URL and SUPABASE_SERVICE_KEY.")
    base_headers = {
        "apikey": cfg["supabase_key"],
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if not cfg["supabase_key"].startswith("sb_secret_"):
        base_headers["Authorization"] = "Bearer " + cfg["supabase_key"]
    base_headers.update(headers or {})
    response = _SESSION.request(
        method, cfg["supabase_url"] + path,
        json=json_body, headers=base_headers, timeout=(10, 45)
    )
    if not response.ok:
        raise FilmPipelineError(f"Supabase HTTP {response.status_code}: {response.text[:500]}")
    if not response.content:
        return None
    try:
        return response.json()
    except ValueError:
        return response.text


def _update_job(job_id: str, **fields: Any) -> None:
    fields["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    _rest(
        "PATCH",
        f"/rest/v1/{_TABLE}?id=eq.{quote(job_id)}",
        json_body=fields,
        headers={"Prefer": "return=minimal"},
    )


def _get_job(job_id: str) -> dict[str, Any]:
    rows = _rest("GET", f"/rest/v1/{_TABLE}?id=eq.{quote(job_id)}&select=*&limit=1")
    if not isinstance(rows, list) or not rows:
        raise FilmPipelineError("Film job was not found.")
    return rows[0]


def submit_film_job(owner_id: str, plan: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(owner_id, str) or not re.fullmatch(r"[0-9a-fA-F-]{36}", owner_id):
        raise FilmPipelineError("A verified Supabase owner ID is required.")
    scenes = validate_film_plan(plan)
    plan_id = str(plan.get("id") or "").strip()
    if not plan_id:
        raise FilmPipelineError("The creative plan ID is missing.")
    existing = _rest("GET", f"/rest/v1/{_TABLE}?owner_id=eq.{quote(owner_id)}&plan_id=eq.{quote(plan_id)}&status=not.eq.failed&select=id,status,progress&limit=1")
    if isinstance(existing, list) and existing:
        return {"id": existing[0]["id"], "status": existing[0]["status"], "progress": existing[0].get("progress", 0), "reused": True}
    job_id = str(uuid.uuid4())
    title = str((plan.get("plan") or plan).get("title") or "FMStar Film")[:180]
    row = {
        "id": job_id,
        "owner_id": owner_id,
        "plan_id": plan_id,
        "status": "queued",
        "stage": "queued",
        "progress": 0,
        "title": title,
        "plan": plan,
        "scenes": [{"scene_number": s["scene_number"], "status": "queued"} for s in scenes],
        "artifact": None,
        "error_message": None,
    }
    _rest("POST", f"/rest/v1/{_TABLE}", json_body=row, headers={"Prefer": "return=representation"})
    return {"id": job_id, "status": "queued", "progress": 0, "scene_count": len(scenes)}


def get_film_job(job_id: str, owner_id: str) -> dict[str, Any] | None:
    rows = _rest(
        "GET",
        f"/rest/v1/{_TABLE}?id=eq.{quote(job_id)}&owner_id=eq.{quote(owner_id)}&select=id,status,stage,progress,title,scenes,artifact,error_message,created_at,updated_at&limit=1"
    )
    return rows[0] if isinstance(rows, list) and rows else None


def _omni_post(path: str, body: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
    cfg = _config()
    if not cfg["omni_url"] or not cfg["omni_key"]:
        raise FilmPipelineError("OmniRoute is not configured on the Render service.")
    response = _SESSION.post(
        cfg["omni_url"] + path,
        json=body,
        headers={"Authorization": "Bearer " + cfg["omni_key"], "Content-Type": "application/json"},
        timeout=(15, 900),
    )
    if not response.ok:
        # Do not retry: the upstream may already have accepted or charged a request.
        raise FilmPipelineError(f"OmniRoute {response.status_code}: {response.text[:500]}")
    payload = response.json()
    if not isinstance(payload, dict):
        raise FilmPipelineError("OmniRoute returned an invalid response.")
    return payload, {k.lower(): v for k, v in response.headers.items()}


def _download(url: str, target: Path, expected: str) -> int:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise FilmPipelineError("Media provider returned a non-HTTPS asset URL.")
    total = 0
    with _SESSION.get(url, stream=True, timeout=(15, 180), allow_redirects=True) as response:
        response.raise_for_status()
        final = urlparse(response.url)
        if final.scheme != "https":
            raise FilmPipelineError("Media download redirected away from HTTPS.")
        content_type = response.headers.get("Content-Type", "").lower()
        if expected == "video" and content_type and not content_type.startswith("video/") and "octet-stream" not in content_type:
            raise FilmPipelineError(f"Expected a video asset, received {content_type}.")
        if expected == "audio" and content_type and not content_type.startswith("audio/") and "octet-stream" not in content_type:
            raise FilmPipelineError(f"Expected an audio asset, received {content_type}.")
        with target.open("wb") as output:
            for chunk in response.iter_content(1024 * 1024):
                if not chunk:
                    continue
                total += len(chunk)
                if total > _MAX_DOWNLOAD_BYTES:
                    raise FilmPipelineError("Media asset exceeds the 300 MB safety limit.")
                output.write(chunk)
    if total < 1024:
        raise FilmPipelineError("Media provider returned an empty or invalid asset.")
    return total


def _response_cost(headers: dict[str, str]) -> float | None:
    try:
        return float(headers["x-omniroute-response-cost"]) if headers.get("x-omniroute-response-cost") else None
    except (TypeError, ValueError):
        return None


def _generate_lyrics(prompt: str, dialect: str, mood: str) -> dict[str, Any]:
    payload, headers = _omni_post("/v1/chat/completions", {
        "model": "auto",
        "temperature": 0.8,
        "messages": [
            {"role": "system", "content": "اكتب كلمات أغنية عربية أصلية قابلة للغناء، ببنية مقطعين ولازمة وجسر، دون اقتباس أو شرح."},
            {"role": "user", "content": f"الفكرة: {prompt}\nاللهجة: {dialect}\nالمزاج: {mood}"},
        ],
    })
    text = payload.get("choices", [{}])[0].get("message", {}).get("content")
    if not isinstance(text, str) or not text.strip():
        raise FilmPipelineError("OmniRoute did not return usable lyrics.")
    return {
        "text": text.strip()[:12000],
        "model": headers.get("x-omniroute-model", "auto"),
        "provider": headers.get("x-omniroute-provider"),
        "estimated_usd": float(headers["x-omniroute-response-cost"]) if headers.get("x-omniroute-response-cost") else None,
        "request_id": headers.get("x-omniroute-request-id"),
    }


def _save_media(payload: dict[str, Any], kind: str, target: Path) -> None:
    url = extract_media_url(payload, kind)
    if url:
        _download(url, target, kind)
        return
    data = payload.get("data", [{}])
    first = data[0] if isinstance(data, list) and data else {}
    encoded = (first.get("b64_json") if isinstance(first, dict) else None) or payload.get("b64_json")
    if isinstance(encoded, str) and encoded:
        try:
            raw = base64.b64decode(encoded, validate=True)
        except Exception as exc:
            raise FilmPipelineError("Provider returned invalid base64 media.") from exc
        if len(raw) < 1024 or len(raw) > _MAX_DOWNLOAD_BYTES:
            raise FilmPipelineError("Provider base64 media is empty or exceeds the 300 MB safety limit.")
        target.write_bytes(raw)
        return
    raise FilmPipelineError(f"{kind} provider did not return a downloadable URL or base64 artifact; asynchronous jobs are not yet supported.")


def _generate_music(prompt: str, plan: dict[str, Any], target: Path) -> dict[str, Any]:
    cfg = _config()
    if not cfg["music_model"]:
        raise FilmPipelineError("OMNIROUTE_MUSIC_MODEL is not configured on Render.")
    raw_plan = plan.get("plan") if isinstance(plan.get("plan"), dict) else plan
    dialect = str(raw_plan.get("dialect") or "العربية الفصحى")
    mood = str(raw_plan.get("mood") or raw_plan.get("genre") or "سينمائي")
    lyrics_meta = _generate_lyrics(prompt, dialect, mood)
    lyrics = lyrics_meta["text"]
    duration = sum(int(s["duration_seconds"]) for s in validate_film_plan(plan))
    payload, headers = _omni_post("/v1/music/generations", {
        "model": cfg["music_model"],
        "prompt": f"{mood} cinematic soundtrack. {prompt}\nاستخدم الكلمات التالية في الغناء:\n{lyrics}",
        "lyrics": lyrics,
        "duration": min(300, max(10, duration)),
        "instrumental": False,
        "is_instrumental": False,
    })
    _save_media(payload, "audio", target)
    return {
        "lyrics": lyrics,
        "lyrics_model": lyrics_meta["model"],
        "lyrics_provider": lyrics_meta["provider"],
        "lyrics_estimated_usd": lyrics_meta["estimated_usd"],
        "source": "OmniRoute", "model": headers.get("x-omniroute-model", cfg["music_model"]),
        "provider": headers.get("x-omniroute-provider"),
        "estimated_usd": float(headers["x-omniroute-response-cost"]) if headers.get("x-omniroute-response-cost") else None,
        "request_id": headers.get("x-omniroute-request-id"),
    }


def _generate_scene(scene: dict[str, Any], plan: dict[str, Any], target: Path) -> dict[str, Any]:
    cfg = _config()
    if not cfg["video_model"]:
        raise FilmPipelineError("OMNIROUTE_VIDEO_MODEL is not configured on Render.")
    raw_plan = plan.get("plan") if isinstance(plan.get("plan"), dict) else plan
    bible = raw_plan.get("creative_bible") or {}
    visual = str(scene.get("visual_description") or scene.get("action") or "")
    prompt = "\n".join([
        "Create one continuous cinematic shot for a larger film.",
        "Maintain visual continuity with this creative bible: " + json.dumps(bible, ensure_ascii=False)[:2500],
        "Scene " + str(scene["scene_number"]) + ": " + visual,
        "Camera: " + str(scene.get("camera") or "cinematic camera movement"),
        "Lighting: " + str(scene.get("lighting") or "cinematic lighting"),
        "Action: " + str(scene.get("action") or visual),
        "Transition intention: " + str(scene.get("transition") or "clean cut"),
        "No subtitles, no logos, no watermarks.",
    ])
    payload, headers = _omni_post("/v1/videos/generations", {
        "model": cfg["video_model"],
        "prompt": prompt,
        "duration": int(scene["duration_seconds"]),
    })
    try:
        _save_media(payload, "video", target)
    except FilmPipelineError as exc:
        raise FilmPipelineError(
            f"Scene {scene['scene_number']}: {exc} OmniRoute/provider asynchronous polling must be configured before this provider can be used."
        ) from exc
    return {
        "scene_number": scene["scene_number"], "status": "completed", "source": "OmniRoute",
        "model": headers.get("x-omniroute-model", cfg["video_model"]),
        "provider": headers.get("x-omniroute-provider"),
        "estimated_usd": float(headers["x-omniroute-response-cost"]) if headers.get("x-omniroute-response-cost") else None,
        "request_id": headers.get("x-omniroute-request-id"),
    }


def _upload_mp4(job: dict[str, Any], file_path: Path) -> dict[str, Any]:
    cfg = _config()
    bucket = cfg["bucket"]
    object_path = f"{job['owner_id']}/{job['id']}/final.mp4"
    headers = {
        "apikey": cfg["supabase_key"],
        "Content-Type": "video/mp4",
        "x-upsert": "true",
    }
    if not cfg["supabase_key"].startswith("sb_secret_"):
        headers["Authorization"] = "Bearer " + cfg["supabase_key"]
    with file_path.open("rb") as source:
        response = _SESSION.post(
            f"{cfg['supabase_url']}/storage/v1/object/{quote(bucket)}/{quote(object_path, safe='/')}",
            data=source, headers=headers, timeout=(20, 900),
        )
    if not response.ok:
        raise FilmPipelineError(f"Supabase Storage upload failed ({response.status_code}): {response.text[:400]}")
    signed = _SESSION.post(
        f"{cfg['supabase_url']}/storage/v1/object/sign/{quote(bucket)}/{quote(object_path, safe='/')}",
        json={"expiresIn": 604800},
        headers={"apikey": cfg["supabase_key"], **({"Authorization": "Bearer " + cfg["supabase_key"]} if not cfg["supabase_key"].startswith("sb_secret_") else {})},
        timeout=(10, 45),
    )
    if not signed.ok:
        raise FilmPipelineError(f"MP4 uploaded but signed download URL creation failed: {signed.text[:400]}")
    signed_path = signed.json().get("signedURL") or signed.json().get("signedUrl")
    if not signed_path:
        raise FilmPipelineError("MP4 uploaded but Supabase did not return a signed URL.")
    if signed_path.startswith("/"):
        signed_path = cfg["supabase_url"] + "/storage/v1" + signed_path
    return {
        "url": signed_path,
        "bucket": bucket,
        "path": object_path,
        "mime_type": "video/mp4",
        "bytes": file_path.stat().st_size,
        "expires_in_seconds": 604800,
    }


def _render_job(job_id: str) -> None:
    completed_scenes = []
    scene_records = []
    scenes = []
    try:
        job = _get_job(job_id)
        plan = job.get("plan") or {}
        scenes = validate_film_plan(plan)
        raw_plan = plan.get("plan") if isinstance(plan.get("plan"), dict) else plan
        prompt = str(raw_plan.get("logline") or raw_plan.get("title") or "FMStar cinematic film")
        scene_records = [{"scene_number": s["scene_number"], "status": "queued"} for s in scenes]
        _update_job(job_id, status="processing", stage="music", progress=2, error_message=None)
        with tempfile.TemporaryDirectory(prefix="fmstar-film-") as temp_dir:
            work = Path(temp_dir)
            music_path = work / "music.audio"
            music_meta = _generate_music(prompt, plan, music_path)
            _update_job(job_id, stage="video_scenes", progress=10, music={"lyrics": music_meta["lyrics"]})
            normalized = []
            import imageio_ffmpeg
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            for index, scene in enumerate(scenes, start=1):
                source = work / f"scene-{index:02d}-source.mp4"
                scene_meta = _generate_scene(scene, plan, source)
                normalized_path = work / f"scene-{index:02d}.mp4"
                command = [
                    ffmpeg, "-hide_banner", "-y", "-i", str(source),
                    "-vf", "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30",
                    "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(normalized_path),
                ]
                run = subprocess.run(command, capture_output=True, text=True, timeout=600)
                if run.returncode != 0 or not normalized_path.exists() or normalized_path.stat().st_size < 1024:
                    raise FilmPipelineError(f"FFmpeg could not normalize scene {index}: {run.stderr[-500:]}")
                normalized.append(normalized_path)
                completed_scenes.append(scene_meta)
                scene_records[index - 1] = scene_meta
                progress = 10 + int(75 * index / len(scenes))
                _update_job(job_id, stage="video_scenes", progress=progress, scenes=scene_records)
            concat_file = work / "concat.txt"
            concat_file.write_text("".join("file '" + str(path).replace("'", "'\\''") + "'\n" for path in normalized), encoding="utf-8")
            output = work / "fmstar-final.mp4"
            mux_command = build_ffmpeg_mux_command(ffmpeg, str(concat_file), str(music_path), str(output))
            mux = subprocess.run(mux_command, capture_output=True, text=True, timeout=900)
            if mux.returncode != 0 or not output.exists() or output.stat().st_size < 100_000:
                raise FilmPipelineError("FFmpeg final mux failed: " + mux.stderr[-800:])
            if output.stat().st_size > 50 * 1024 * 1024:
                raise FilmPipelineError("The final MP4 exceeds the 50 MB upload limit. Reduce the film duration or scene complexity and generate again.")
            verify = subprocess.run(
                [ffmpeg, "-v", "error", "-i", str(output), "-f", "null", "-"],
                capture_output=True, text=True, timeout=900,
            )
            if verify.returncode != 0:
                raise FilmPipelineError("Final MP4 failed full decode verification: " + verify.stderr[-800:])
            _update_job(job_id, stage="upload", progress=92, scenes=scene_records)
            artifact = _upload_mp4(job, output)
            cost_values = [item.get("estimated_usd") for item in completed_scenes] + [music_meta.get("estimated_usd"), music_meta.get("lyrics_estimated_usd")]
            known_costs = [value for value in cost_values if isinstance(value, (int, float))]
            total_cost = sum(known_costs) if len(known_costs) == len(cost_values) else None
            _update_job(
                job_id, status="completed", stage="completed", progress=100,
                scenes=completed_scenes, artifact=artifact,
                music=music_meta,
                cost={"estimated_usd": total_cost, "all_stages_reported": total_cost is not None, "source": "OmniRoute response headers"},
                error_message=None,
            )
    except Exception as exc:
        _update_job(job_id, status="failed", stage="failed", progress=0 if not scenes else (10 + int(75 * len(completed_scenes) / len(scenes))), scenes=scene_records, error_message=str(exc)[:1000])


def _claim_next_job() -> dict[str, Any] | None:
    rows = _rest("GET", f"/rest/v1/{_TABLE}?status=eq.queued&select=id&order=created_at.asc&limit=1")
    if not isinstance(rows, list) or not rows:
        return None
    job_id = rows[0]["id"]
    claimed = _rest(
        "PATCH",
        f"/rest/v1/{_TABLE}?id=eq.{quote(job_id)}&status=eq.queued",
        json_body={"status": "processing", "stage": "starting", "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())},
        headers={"Prefer": "return=representation"},
    )
    return claimed[0] if isinstance(claimed, list) and claimed else None


def _worker_loop() -> None:
    while True:
        try:
            job = _claim_next_job()
            if job:
                _render_job(job["id"])
            else:
                time.sleep(5)
        except Exception:
            time.sleep(10)


def start_film_pipeline_worker() -> None:
    global _STARTED
    with _LOCK:
        if _STARTED:
            return
        _STARTED = True
        thread = threading.Thread(target=_worker_loop, name="fmstar-film-worker", daemon=True)
        thread.start()


def internal_token_valid(value: str) -> bool:
    expected = os.getenv("FMSTAR_RENDER_TOKEN", "")
    return bool(expected and value and secrets.compare_digest(expected, value))
