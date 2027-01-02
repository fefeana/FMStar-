import os
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from fmstar_film_pipeline import (
    FilmPipelineError,
    build_ffmpeg_mux_command,
    extract_media_url,
    internal_token_valid,
    validate_film_plan,
)
import imageio_ffmpeg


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

    def test_bundled_ffmpeg_can_encode_and_decode_mp4(self):
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        with tempfile.TemporaryDirectory() as folder:
            output = os.path.join(folder, "smoke.mp4")
            encode = subprocess.run([
                ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "color=c=blue:s=320x240:d=1:r=24",
                "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                "-shortest", output,
            ], capture_output=True, text=True, timeout=90)
            self.assertEqual(encode.returncode, 0, encode.stderr[-1000:])
            self.assertGreater(os.path.getsize(output), 1024)
            decode = subprocess.run([
                ffmpeg, "-hide_banner", "-v", "error", "-i", output, "-f", "null", "-"
            ], capture_output=True, text=True, timeout=90)
            self.assertEqual(decode.returncode, 0, decode.stderr[-1000:])

    def test_internal_renderer_token_uses_constant_time_comparison(self):
        with patch.dict(os.environ, {"FMSTAR_RENDER_TOKEN": "test-only-secret"}):
            self.assertTrue(internal_token_valid("test-only-secret"))
            self.assertFalse(internal_token_valid("wrong-secret"))


if __name__ == "__main__":
    unittest.main()
