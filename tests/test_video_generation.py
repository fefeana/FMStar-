import io
import unittest
from unittest.mock import patch

from scripts import video_generation


class OmniRootVideoTests(unittest.TestCase):
    def test_image_to_video_returns_completed_video_url(self):
        captured = {}

        def fake_request(url, key, method="GET", payload=None, timeout=25, request_id=None, operation=None):
            captured.update(url=url, method=method, payload=payload, request_id=request_id)
            return {"data": [{"url": "https://cdn.example.test/image-video.mp4", "format": "mp4"}]}, {
                "X-OmniRoute-Provider": "runway",
                "X-OmniRoute-Response-Cost": "0.0000000000",
            }

        with patch.object(video_generation, "_config", return_value=("https://omni.example/v1", "secret")):
            with patch.object(video_generation, "_video_route_model", return_value="runway/gen-3"):
                with patch.object(video_generation, "_request", side_effect=fake_request):
                    result = video_generation.submit_image_to_video(
                        "A cinematic sunrise", "data:image/png;base64,AAAA"
                    )

        self.assertEqual(captured["url"], "https://omni.example/v1/videos/generations")
        self.assertEqual(captured["method"], "POST")
        self.assertEqual(captured["payload"]["model"], "runway/gen-3")
        self.assertEqual(captured["payload"]["image"], "data:image/png;base64,AAAA")
        self.assertTrue(captured["request_id"])
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["video_url"], "https://cdn.example.test/image-video.mp4")
        self.assertEqual(result["provider_name"], "runway")

    def test_text_to_video_returns_completed_video_url(self):
        def fake_request(url, key, method="GET", payload=None, timeout=25, request_id=None, operation=None):
            return {"data": [{"url": "https://cdn.example.test/text-video.mp4"}]}, {}

        with patch.object(video_generation, "_config", return_value=("https://omni.example/v1", "secret")):
            with patch.object(video_generation, "_video_route_model", return_value="runway/gen-3"):
                with patch.object(video_generation, "_request", side_effect=fake_request):
                    result = video_generation.submit_text_to_video("A tiny astronaut walking on Mars")

        self.assertEqual(result["video_url"], "https://cdn.example.test/text-video.mp4")
        self.assertEqual(result["status"], "completed")

    def test_explicit_combo_alias_is_passed_through_unchanged(self):
        with patch.dict("os.environ", {"OMNIROOT_VIDEO_COMBO": "saved-video-route"}, clear=True):
            self.assertEqual(video_generation._video_route_model(), "saved-video-route")

    def test_explicit_video_model_override_is_passed_through(self):
        with patch.dict("os.environ", {"OMNIROOT_VIDEO_MODEL": "runway/gen-3"}, clear=True):
            self.assertEqual(video_generation._video_route_model(), "runway/gen-3")

    def test_discovers_a_single_available_video_model_without_combo(self):
        requested = []

        def fake_request(url, key, method="GET", payload=None, timeout=25, request_id=None, operation=None):
            requested.append((url, method))
            return {"data": [
                {"id": "runway/gen-3", "owned_by": "runway", "type": "video"},
                {"id": "openai/gpt-4.1", "owned_by": "openai", "type": "text"},
            ]}, {}

        with patch.dict("os.environ", {}, clear=True):
            with patch.object(video_generation, "_request", side_effect=fake_request):
                self.assertEqual(
                    video_generation._video_route_model("https://omni.example/v1", "secret"),
                    "runway/gen-3",
                )
        self.assertEqual(requested, [("https://omni.example/v1/videos/generations", "GET")])

    def test_refuses_to_guess_when_multiple_video_models_are_available(self):
        def fake_request(url, key, method="GET", payload=None, timeout=25, request_id=None, operation=None):
            return {"data": [
                {"id": "runway/gen-3", "owned_by": "runway", "type": "video"},
                {"id": "kling/v1.6", "owned_by": "kling", "type": "video"},
            ]}, {}

        with patch.dict("os.environ", {}, clear=True):
            with patch.object(video_generation, "_request", side_effect=fake_request):
                with self.assertRaises(video_generation.VideoGenerationError) as ctx:
                    video_generation._video_route_model("https://omni.example/v1", "secret")
        self.assertEqual(ctx.exception.code, "video_model_selection_required")
        self.assertEqual(ctx.exception.http_status, 503)
        self.assertIn("runway/gen-3", str(ctx.exception))
        self.assertIn("kling/v1.6", str(ctx.exception))

    def test_reports_no_video_model_when_catalog_is_empty(self):
        with patch.dict("os.environ", {}, clear=True):
            with patch.object(video_generation, "_request", return_value=({"data": []}, {})):
                with self.assertRaises(video_generation.VideoGenerationError) as ctx:
                    video_generation._video_route_model("https://omni.example/v1", "secret")
        self.assertEqual(ctx.exception.code, "no_video_model_available")

    def test_custom_image_field_is_respected(self):
        captured = {}

        def fake_request(url, key, method="GET", payload=None, timeout=25, request_id=None, operation=None):
            captured.update(payload=payload)
            return {"data": [{"url": "https://cdn.example.test/custom-field.mp4"}]}, {}

        with patch.dict("os.environ", {"OMNIROOT_VIDEO_IMAGE_FIELD": "first_frame"}, clear=True):
            with patch.object(video_generation, "_config", return_value=("https://omni.example/v1", "secret")):
                with patch.object(video_generation, "_video_route_model", return_value="runway/gen-3"):
                    with patch.object(video_generation, "_request", side_effect=fake_request):
                        video_generation.submit_image_to_video("Sunrise", "data:image/png;base64,AAAA")
        self.assertIn("first_frame", captured["payload"])
        self.assertNotIn("image", captured["payload"])

    def test_missing_completed_video_url_is_not_reported_as_success(self):
        def fake_request(url, key, method="GET", payload=None, timeout=25, request_id=None, operation=None):
            return {"id": "upstream-task-123", "status": "queued"}, {}

        with patch.object(video_generation, "_config", return_value=("https://omni.example/v1", "secret")):
            with patch.object(video_generation, "_video_route_model", return_value="runway/gen-3"):
                with patch.object(video_generation, "_request", side_effect=fake_request):
                    with self.assertRaises(video_generation.VideoGenerationError) as ctx:
                        video_generation.submit_image_to_video(
                            "A cinematic sunrise", "data:image/png;base64,AAAA"
                        )
        self.assertEqual(ctx.exception.code, "video_result_missing")

    def test_extract_result_reads_nested_video_result(self):
        raw = {
            "data": {
                "task_id": "nested-task-789",
                "status": "completed",
                "result": {"output": {"video_url": "https://cdn.example.test/nested.mp4"}},
            }
        }
        task_id, video_url, status, _ = video_generation._extract_result(raw)
        self.assertEqual(task_id, "nested-task-789")
        self.assertEqual(video_url, "https://cdn.example.test/nested.mp4")
        self.assertEqual(status, "completed")

    def test_upstream_auth_error_does_not_leak_credentials_or_query(self):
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
                    operation="video model discovery",
                )
        self.assertEqual(ctx.exception.code, "upstream_rejected")
        self.assertIn("AUTH_001", str(ctx.exception))
        self.assertNotIn("secret-key", str(ctx.exception))
        self.assertNotIn("never-show-this", str(ctx.exception))

    def test_legacy_task_polling_guard_remains_explicit(self):
        with self.assertRaises(video_generation.VideoGenerationError) as ctx:
            video_generation.retrieve_video_task("legacy-task")
        self.assertEqual(ctx.exception.code, "video_task_polling_not_supported")
        self.assertEqual(ctx.exception.http_status, 410)


if __name__ == "__main__":
    unittest.main()
