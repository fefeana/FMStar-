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
            with patch.object(video_generation, "_model_from_catalog", return_value="runway/gen-3"):
                with patch.object(video_generation, "_request", side_effect=fake_request):
                    result = video_generation.submit_image_to_video(
                        "A cinematic sunrise", "data:image/png;base64,AAAA"
                    )

        self.assertEqual(captured["url"], "https://omni.example/v1/videos/generations")
        self.assertEqual(captured["method"], "POST")
        self.assertEqual(captured["payload"]["model"], "runway/gen-3")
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
            with patch.object(video_generation, "_model_from_catalog", return_value="runway/gen-3"):
                with patch.object(video_generation, "_request", side_effect=fake_request):
                    result = video_generation.submit_text_to_video("A tiny astronaut walking on Mars")

        self.assertEqual(captured["url"], "https://omni.example/v1/videos/generations")
        self.assertEqual(captured["method"], "POST")
        self.assertEqual(captured["payload"]["prompt"], "A tiny astronaut walking on Mars")
        self.assertNotIn("image", captured["payload"])
        self.assertEqual(result["task_id"], "text-video-task-456")

    def test_video_model_resolution_uses_dedicated_video_catalog(self):
        captured = {}

        def fake_request(url, key, method="GET", payload=None, timeout=25, request_id=None, operation=None):
            captured["url"] = url
            return {
                "object": "list",
                "data": [
                    {"id": "google/gemini-2.5-flash", "owned_by": "google"},
                    {"id": "runway/gen-3", "owned_by": "runway"},
                ],
            }, {}

        with patch.object(video_generation, "_request", side_effect=fake_request):
            model = video_generation._model_from_catalog("https://omni.example/v1", "secret")

        self.assertEqual(captured["url"], "https://omni.example/v1/videos/generations")
        self.assertEqual(model, "runway/gen-3")

    def test_catalog_prefers_seedance_then_veo_over_other_video_models(self):
        catalog = {
            "data": [
                {"id": "google/gemini-2.5-flash", "capabilities": ["text", "chat"]},
                {"id": "google/veo-3.1", "output_modalities": ["video"]},
                {"id": "bytedance/seedance-2.5", "supported_tasks": ["text-to-video", "image-to-video"]},
                {"id": "other/video-gen", "output_modalities": ["video"]},
            ]
        }
        with patch.object(video_generation, "_request", return_value=(catalog, {})):
            self.assertEqual(
                video_generation._model_from_catalog("https://omni.example/v1", "secret"),
                "bytedance/seedance-2.5",
            )

    def test_no_fallback_to_text_or_ffmpeg_when_video_model_missing(self):
        with patch.object(video_generation, "_config", return_value=("https://omni.example/v1", "secret")):
            with patch.object(video_generation, "_model_from_catalog", side_effect=video_generation.VideoGenerationError("video_model_unavailable", "no video model", 503)):
                with self.assertRaises(video_generation.VideoGenerationError) as ctx:
                    video_generation.submit_image_to_video("prompt", "data:image/png;base64,AAAA")
        self.assertEqual(ctx.exception.code, "video_model_unavailable")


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
