import os
import unittest
from unittest.mock import patch

from scripts.audio_studio import get_audio_provider_status
from scripts.video_orchestrator import is_video_provider_configured, submit_video_job


class AudioVideoContractTests(unittest.TestCase):
    def test_vibevoice_is_not_reported_configured_without_url(self):
        with patch.dict(os.environ, {"VIBEVOICE_BASE_URL": ""}, clear=False):
            status = get_audio_provider_status()
        self.assertFalse(status["providers"]["speech"]["vibevoice"]["configured"])
        self.assertEqual(status["providers"]["speech"]["vibevoice"]["role"], "speech_tts")

    def test_video_worker_requires_configuration(self):
        with patch.dict(os.environ, {"FMSTAR_VIDEO_API_URL": ""}, clear=False):
            self.assertFalse(is_video_provider_configured())
            with self.assertRaises(RuntimeError):
                submit_video_job(prompt="test")

    def test_video_worker_rejects_non_image_reference(self):
        with patch.dict(os.environ, {"FMSTAR_VIDEO_API_URL": "https://worker.example/render"}, clear=False):
            with self.assertRaises(ValueError):
                submit_video_job(prompt="test", reference_image="data:text/plain;base64,Zm9v")


if __name__ == "__main__":
    unittest.main()
