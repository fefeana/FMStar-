import os
import unittest
from unittest.mock import patch

from fmstar_film_pipeline import (
    FilmPipelineError,
    build_ffmpeg_mux_command,
    extract_media_url,
    internal_token_valid,
    validate_film_plan,
)


class FilmPipelineTests(unittest.TestCase):
    def test_validates_storyboard_and_normalizes_scene_durations(self):
        plan = {"plan": {"scenes": [
            {"visual_description": "مدينة عند الغروب", "duration_seconds": 99},
            {"action": "الشخصية تمشي", "duration_seconds": 1},
        ]}}
        scenes = validate_film_plan(plan)
        self.assertEqual(len(scenes), 2)
        self.assertEqual(scenes[0]["duration_seconds"], 15)
        self.assertEqual(scenes[1]["duration_seconds"], 3)
        self.assertEqual(scenes[1]["scene_number"], 2)

    def test_rejects_empty_or_oversized_storyboards(self):
        with self.assertRaises(FilmPipelineError):
            validate_film_plan({"plan": {"scenes": []}})
        scenes = [{"visual_description": f"scene {i}"} for i in range(13)]
        with self.assertRaises(FilmPipelineError):
            validate_film_plan({"plan": {"scenes": scenes}})

    def test_rejects_scene_without_visual_description(self):
        with self.assertRaises(FilmPipelineError):
            validate_film_plan({"scenes": [{"duration_seconds": 5}]})

    def test_extracts_only_https_provider_media_urls(self):
        payload = {"data": [{"video_url": "https://cdn.example.test/scene.mp4"}]}
        self.assertEqual(extract_media_url(payload, "video"), "https://cdn.example.test/scene.mp4")
        self.assertIsNone(extract_media_url({"url": "http://example.test/scene.mp4"}, "video"))
        self.assertIsNone(extract_media_url({"id": "provider-job"}, "video"))

    def test_mux_command_concatenates_video_and_loops_soundtrack(self):
        command = build_ffmpeg_mux_command("ffmpeg", "scenes.txt", "music.mp3", "final.mp4")
        self.assertIn("-stream_loop", command)
        self.assertIn("-shortest", command)
        self.assertIn("libx264", command)
        self.assertEqual(command[-1], "final.mp4")

    def test_internal_renderer_token_uses_constant_time_comparison(self):
        with patch.dict(os.environ, {"FMSTAR_RENDER_TOKEN": "test-only-secret"}):
            self.assertTrue(internal_token_valid("test-only-secret"))
            self.assertFalse(internal_token_valid("wrong-secret"))


if __name__ == "__main__":
    unittest.main()
