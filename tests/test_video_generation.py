import unittest
from unittest.mock import patch

from scripts import video_generation


class OmniRootVideoTests(unittest.TestCase):
    def test_image_to_video_returns_completed_mp4_url(self):
        captured = {}

        def fake_request(url, key, method="GET", payload=None, timeout=25, request_id=None, operation=None):
            captured.update(url=url, key=key, method=method, payload=payload, request_id=request_id)
            return {
                "created": 1797465600,
                "data": [{"url": "https://cdn.example.test/image-video.mp4", "format": "mp4"}],
            }, {
                "X-OmniRoute-Provider": "runway",
                "X-OmniRoute-Response-Cost": "0.0000000000",
            }

        with patch.object(video_generation, "_config", return_value=("https://omni.example/v1", "secret")):
            with patch.object(video_generation, "_video_route_model", return_value="fmstar-video-auto"):
                with patch.object(video_generation, "_request", side_effect=fake_request):
                    result = video_generation.submit_image_to_video(
                        "A cinematic sunrise", "data:image/png;base64,AAAA"
                    )

        self.assertEqual(captured["url"], "https://omni.example/v1/videos/generations")
        self.assertEqual(captured["method"], "POST")
        self.assertEqual(captured["payload"]["model"], "fmstar-video-auto")
        self.assertEqual(captured["payload"]["image"], "data:image/png;base64,AAAA")
        self.assertTrue(captured["request_id"])
        self.assertIsNone(result["task_id"])
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["video_url"], "https://cdn.example.test/image-video.mp4")
        self.assertEqual(result["provider_name"], "runway")

    def test_text_to_video_returns_completed_mp4_url(self):
        captured = {}

        def fake_request(url, key, method="GET", payload=None, timeout=25, request_id=None, operation=None):
            captured.update(url=url, method=method, payload=payload, request_id=request_id)
            return {
                "created": 1797465600,
                "data": [{"url": "https://cdn.example.test/text-video.mp4", "format": "mp4"}],
            }, {"X-OmniRoute-Provider": "runway"}

        with patch.object(video_generation, "_config", return_value=("https://omni.example/v1", "secret")):
            with patch.object(video_generation, "_video_route_model", return_value="fmstar-video-auto"):
                with patch.object(video_generation, "_request", side_effect=fake_request):
                    result = video_generation.submit_text_to_video("A tiny astronaut walking on Mars")

        self.assertEqual(captured["url"], "https://omni.example/v1/videos/generations")
        self.assertEqual(captured["method"], "POST")
        self.assertEqual(captured["payload"]["prompt"], "A tiny astronaut walking on Mars")
        self.assertNotIn("image", captured["payload"])
        self.assertIsNone(result["task_id"])
        self.assertEqual(result["video_url"], "https://cdn.example.test/text-video.mp4")

    def test_video_route_uses_explicit_omniroot_combo_alias(self):
        with patch.dict("os.environ", {"OMNIROOT_VIDEO_COMBO": "fmstar-video-auto"}, clear=True):
            self.assertEqual(video_generation._video_route_model(), "fmstar-video-auto")

    def test_video_route_accepts_explicit_provider_model_override(self):
        with patch.dict("os.environ", {"OMNIROOT_VIDEO_MODEL": "runway/gen-3"}, clear=True):
            self.assertEqual(video_generation._video_route_model(), "runway/gen-3")

    def test_video_route_discovers_combo_from_management_catalog_and_video_models(self):
        requested = []

        def fake_request(url, key, method="GET", payload=None, timeout=25, request_id=None, operation=None):
            requested.append(url)
            if url.endswith("/videos/generations"):
                return {"data": [
                    {"id": "runway/gen-3", "owned_by": "runway", "type": "video"},
                    {"id": "kling/kling-v1.6-i2v", "owned_by": "kling", "type": "video"},
                ]}, {}
            if "/api/combos" in url:
                return {"combos": [
                    {"name": "chat-only", "isActive": True, "models": ["openai/gpt-4.1"]},
                    {"name": "fmstar-video-auto", "isActive": True, "models": [
                        {"kind": "model", "providerId": "runway", "model": "gen-3"},
                    ]},
                ]}, {}
            raise AssertionError("Unexpected discovery URL: " + url)

        with patch.dict("os.environ", {}, clear=True):
            with patch.object(video_generation, "_config", return_value=("https://omni.example/v1", "secret")):
                with patch.object(video_generation, "_request", side_effect=fake_request):
                    self.assertEqual(video_generation._video_route_model(), "fmstar-video-auto")

        self.assertIn("https://omni.example/api/combos?limit=100&offset=0", requested)
        self.assertIn("https://omni.example/v1/videos/generations", requested)

    def test_video_route_does_not_guess_when_manage_scope_is_missing(self):
        def fake_request(url, key, method="GET", payload=None, timeout=25, request_id=None, operation=None):
            if url.endswith("/videos/generations"):
                return {"data": [{"id": "runway/gen-3", "owned_by": "runway", "type": "video"}]}, {}
            if "/api/combos" in url:
                raise video_generation.VideoGenerationError("upstream_rejected", "forbidden", 403)
            raise AssertionError("The public catalog must not be used to guess Combo cost: " + url)

        with patch.dict("os.environ", {}, clear=True):
            with patch.object(video_generation, "_config", return_value=("https://omni.example/v1", "secret")):
                with patch.object(video_generation, "_request", side_effect=fake_request):
                    with self.assertRaises(video_generation.VideoGenerationError) as ctx:
                        video_generation._video_route_model()
        self.assertEqual(ctx.exception.code, "no_video_route_available")

    def test_video_route_rejects_multi_target_combo_to_avoid_duplicate_billing(self):
        def fake_request(url, key, method="GET", payload=None, timeout=25, request_id=None, operation=None):
            if url.endswith("/videos/generations"):
                return {"data": [
                    {"id": "runway/gen-3", "owned_by": "runway", "type": "video"},
                    {"id": "kling/kling-v1.6-i2v", "owned_by": "kling", "type": "video"},
                ]}, {}
            if "/api/combos" in url:
                return {"combos": [
                    {"name": "fmstar-video-auto", "isActive": True, "models": [
                        {"kind": "model", "providerId": "runway", "model": "gen-3"},
                        {"kind": "model", "providerId": "kling", "model": "kling-v1.6-i2v"},
                    ]},
                ]}, {}
            raise AssertionError("Unexpected discovery URL: " + url)

        with patch.dict("os.environ", {}, clear=True):
            with patch.object(video_generation, "_config", return_value=("https://omni.example/v1", "secret")):
                with patch.object(video_generation, "_request", side_effect=fake_request):
                    with self.assertRaises(video_generation.VideoGenerationError) as ctx:
                        video_generation._video_route_model()
        self.assertEqual(ctx.exception.code, "multi_target_video_combo_requires_review")
        self.assertEqual(ctx.exception.http_status, 503)

    def test_video_route_rejects_chat_only_combos_and_missing_video_routes(self):
        def fake_request(url, key, method="GET", payload=None, timeout=25, request_id=None, operation=None):
            if url.endswith("/videos/generations"):
                return {"data": [{"id": "runway/gen-3", "owned_by": "runway", "type": "video"}]}, {}
            if "/api/combos" in url:
                return {"combos": [
                    {"name": "chat-only", "isActive": True, "models": ["openai/gpt-4.1"]},
                ]}, {}
            if url.endswith("/models"):
                return {"data": [{"id": "chat-only", "owned_by": "combo", "output_modalities": ["text"]}]}, {}
            raise AssertionError("Unexpected discovery URL: " + url)

        with patch.dict("os.environ", {}, clear=True):
            with patch.object(video_generation, "_config", return_value=("https://omni.example/v1", "secret")):
                with patch.object(video_generation, "_request", side_effect=fake_request):
                    with self.assertRaises(video_generation.VideoGenerationError) as ctx:
                        video_generation._video_route_model()
        self.assertEqual(ctx.exception.code, "no_video_route_available")

    def test_missing_completed_video_url_is_not_reported_as_a_queued_task(self):
        def fake_request(url, key, method="GET", payload=None, timeout=25, request_id=None, operation=None):
            return {"id": "upstream-task-123", "status": "queued"}, {}

        with patch.object(video_generation, "_config", return_value=("https://omni.example/v1", "secret")):
            with patch.object(video_generation, "_video_route_model", return_value="fmstar-video-auto"):
                with patch.object(video_generation, "_request", side_effect=fake_request):
                    with self.assertRaises(video_generation.VideoGenerationError) as ctx:
                        video_generation.submit_image_to_video(
                            "A cinematic sunrise", "data:image/png;base64,AAAA"
                        )
        self.assertEqual(ctx.exception.code, "video_result_missing")

    def test_extract_result_reads_nested_video_result_and_task_status(self):
        raw = {
            "data": {
                "task_id": "nested-task-789",
                "status": "completed",
                "result": {
                    "output": {
                        "video_url": "https://cdn.example.test/nested.mp4"
                    }
                }
            }
        }
        task_id, video_url, status, data = video_generation._extract_result(raw)
        self.assertEqual(task_id, "nested-task-789")
        self.assertEqual(video_url, "https://cdn.example.test/nested.mp4")
        self.assertEqual(status, "completed")

    def test_upstream_401_reports_exact_stage_without_leaking_credentials(self):
        import io
        upstream_error = video_generation.urllib.error.HTTPError(
            "https://omni.example/v1/videos/generations?token=never-show-this",
            401,
            "Unauthorized",
            {},
            io.BytesIO(b'{"error":{"code":"AUTH_001","message":"Authentication required"}}'),
        )

        with patch.object(video_generation.urllib.request, "urlopen", side_effect=upstream_error):
            with self.assertRaises(video_generation.VideoGenerationError) as ctx:
                video_generation._request(
                    "https://omni.example/v1/videos/generations?token=never-show-this",
                    "secret-key",
                    method="GET",
                    operation="video model discovery",
                )
        self.assertEqual(ctx.exception.code, "upstream_rejected")
        self.assertEqual(ctx.exception.http_status, 401)
        self.assertIn("GET /v1/videos/generations", str(ctx.exception))
        self.assertIn("operation=video model discovery", str(ctx.exception))
        self.assertIn("AUTH_001", str(ctx.exception))
        self.assertNotIn("secret-key", str(ctx.exception))
        self.assertNotIn("never-show-this", str(ctx.exception))

    def test_legacy_task_polling_route_is_explicitly_disabled(self):
        with self.assertRaises(video_generation.VideoGenerationError) as ctx:
            video_generation.retrieve_video_task("provider-task-654")
        self.assertEqual(ctx.exception.code, "video_task_polling_not_supported")
        self.assertEqual(ctx.exception.http_status, 410)


if __name__ == "__main__":
    unittest.main()
