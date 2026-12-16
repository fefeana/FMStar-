import unittest
from unittest.mock import patch

from scripts import video_generation


class OmniRootVideoTests(unittest.TestCase):
    def test_image_to_video_uses_video_endpoint_and_idempotency(self):
        captured = {}

        def fake_request(url, key, method="GET", payload=None, timeout=25, request_id=None, operation=None):
            captured.update(url=url, key=key, method=method, payload=payload, request_id=request_id)
            return {"id": "video-task-123", "status": "queued", "model": "runway/gen-3"}, {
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
        self.assertEqual(result["task_id"], "video-task-123")
        self.assertEqual(result["provider_name"], "runway")


    def test_text_to_video_uses_video_endpoint_without_image(self):
        captured = {}

        def fake_request(url, key, method="GET", payload=None, timeout=25, request_id=None, operation=None):
            captured.update(url=url, method=method, payload=payload, request_id=request_id)
            return {"id": "text-video-task-456", "status": "queued", "model": "runway/gen-3"}, {
                "X-OmniRoute-Provider": "runway",
            }

        with patch.object(video_generation, "_config", return_value=("https://omni.example/v1", "secret")):
            with patch.object(video_generation, "_video_route_model", return_value="fmstar-video-auto"):
                with patch.object(video_generation, "_request", side_effect=fake_request):
                    result = video_generation.submit_text_to_video("A tiny astronaut walking on Mars")

        self.assertEqual(captured["url"], "https://omni.example/v1/videos/generations")
        self.assertEqual(captured["method"], "POST")
        self.assertEqual(captured["payload"]["prompt"], "A tiny astronaut walking on Mars")
        self.assertNotIn("image", captured["payload"])
        self.assertEqual(result["task_id"], "text-video-task-456")

    def test_video_route_uses_omniroot_combo_alias_without_local_provider_selection(self):
        with patch.dict("os.environ", {"OMNIROOT_VIDEO_COMBO": "fmstar-video-auto"}, clear=True):
            self.assertEqual(video_generation._video_route_model(), "fmstar-video-auto")

    def test_video_route_accepts_explicit_provider_model_override(self):
        with patch.dict("os.environ", {"OMNIROOT_VIDEO_MODEL": "runway/gen-3"}, clear=True):
            self.assertEqual(video_generation._video_route_model(), "runway/gen-3")

    def test_video_route_discovers_omniroot_video_combo_when_no_env_is_set(self):
        with patch.dict("os.environ", {}, clear=True):
            with patch.object(video_generation, "_config", return_value=("https://omni.example/v1", "secret")):
                with patch.object(video_generation, "_request", return_value=({
                    "data": [
                        {"id": "chat-only", "owned_by": "combo", "type": "chat"},
                        {"id": "video-combo-default", "owned_by": "combo", "type": "video"},
                        {"id": "runway/gen-3", "owned_by": "runway", "type": "video"},
                    ]
                }, {})) as request:
                    self.assertEqual(video_generation._video_route_model(), "video-combo-default")
        self.assertEqual(request.call_args.args[0], "https://omni.example/v1/videos/generations")

    def test_video_route_reports_missing_omniroot_video_combo_not_missing_env(self):
        with patch.dict("os.environ", {}, clear=True):
            with patch.object(video_generation, "_config", return_value=("https://omni.example/v1", "secret")):
                with patch.object(video_generation, "_request", return_value=({"data": []}, {})):
                    with self.assertRaises(video_generation.VideoGenerationError) as ctx:
                        video_generation._video_route_model()
        self.assertEqual(ctx.exception.code, "no_video_route_available")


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


    def test_extract_result_supports_omniroute_task_id_and_url_aliases(self):
        raw = {
            "id": "request-not-task",
            "status": "ok",
            "data": {
                "taskId": "provider-task-321",
                "status": "processing",
                "result": {
                    "urls": ["https://cdn.example.test/real-video.mp4"]
                }
            }
        }
        task_id, video_url, status, data = video_generation._extract_result(raw)
        self.assertEqual(task_id, "provider-task-321")
        self.assertEqual(video_url, "https://cdn.example.test/real-video.mp4")
        self.assertEqual(status, "processing")

    def test_retrieve_video_task_uses_documented_task_route_and_extracts_url_alias(self):
        captured = {}

        def fake_request(url, key, method="GET", payload=None, timeout=25, request_id=None, operation=None):
            captured["url"] = url
            return {
                "taskId": "provider-task-654",
                "status": "completed",
                "output": {"url": "https://cdn.example.test/final.mp4"}
            }, {"X-OmniRoute-Provider": "runway"}

        with patch.object(video_generation, "_config", return_value=("https://omni.example/v1", "secret")):
            with patch.object(video_generation, "_request", side_effect=fake_request):
                result = video_generation.retrieve_video_task("provider-task-654")

        self.assertEqual(captured["url"], "https://omni.example/v1/videos/provider-task-654")
        self.assertEqual(result["video_url"], "https://cdn.example.test/final.mp4")
        self.assertEqual(result["status"], "completed")


if __name__ == "__main__":
    unittest.main()
