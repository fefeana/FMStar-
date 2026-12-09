import base64
import shutil
import tempfile
import unittest
from pathlib import Path

from scripts.media_pipeline import MediaPipelineError, render_image_motion_mp4

_PNG = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/"
    "lWQAAAAASUVORK5CYII="
)
_DATA_URL = "data:image/png;base64," + _PNG


class MediaPipelineTests(unittest.TestCase):
    def test_rejects_non_image_payload(self):
        with self.assertRaises(MediaPipelineError):
            render_image_motion_mp4("data:text/plain;base64,SGVsbG8=")

    def test_rejects_mime_signature_mismatch(self):
        fake = base64.b64encode(b"not a png").decode("ascii")
        with self.assertRaises(MediaPipelineError):
            render_image_motion_mp4("data:image/png;base64," + fake)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg toolchain unavailable")
    def test_renders_and_verifies_real_mp4(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            result = render_image_motion_mp4(_DATA_URL, "test", output_dir=temp_dir, duration_seconds=3)
            output = Path(temp_dir) / result["video_url"].rsplit("/", 1)[-1]
            self.assertTrue(result["ok"])
            self.assertTrue(output.exists())
            self.assertGreater(output.stat().st_size, 1024)
            self.assertEqual(result["renderer"], "ffmpeg-still-image-motion")
            self.assertEqual(result["height"], 1920)
            self.assertEqual(result["width"], 1080)


if __name__ == "__main__":
    unittest.main()
