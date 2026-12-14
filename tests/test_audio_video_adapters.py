"""Fail-closed tests for optional FMStar audio/video provider adapters."""
import os
import unittest
from unittest.mock import patch

from scripts.audio_studio import generate_vibevoice_speech, get_audio_provider_status
from scripts.video_orchestrator import is_video_provider_configured, submit_video_job


class AudioVideoAdapterTests(unittest.TestCase):
    def test_audio_status_does_not_claim_unconfigured_providers(self):
        with patch.dict(os.environ, {
            "VIBEVOICE_BASE_URL": "",
            "FMSTAR_MUSIC_API_URL": "",
            "FMSTAR_SFX_API_URL": "",
            "FMSTAR_VIDEO_API_URL": "",
        }, clear=False):
            status = get_audio_provider_status()
        self.assertFalse(status["providers"]["speech"]["vibevoice"]["configured"])
        self.assertFalse(status["providers"]["music"]["configured"])
        self.assertFalse(status["providers"]["sound_effects"]["configured"])
        self.assertFalse(status["providers"]["video"]["configured"])

    def test_vibevoice_fails_closed_when_not_configured(self):
        with patch.dict(os.environ, {"VIBEVOICE_BASE_URL": ""}, clear=False):
            with self.assertRaises(RuntimeError):
                generate_vibevoice_speech("Hello from FMStar")

    def test_video_worker_reports_unconfigured_state(self):
        with patch.dict(os.environ, {"FMSTAR_VIDEO_API_URL": ""}, clear=False):
            self.assertFalse(is_video_provider_configured())
            with self.assertRaises(RuntimeError):
                submit_video_job(prompt="A short film")

    def test_video_worker_rejects_remote_plain_http(self):
        with patch.dict(os.environ, {"FMSTAR_VIDEO_API_URL": "http://example.com/render"}, clear=False):
            with self.assertRaises(RuntimeError):
                submit_video_job(prompt="A short film")

    def test_video_worker_rejects_invalid_reference_image(self):
        with patch.dict(os.environ, {"FMSTAR_VIDEO_API_URL": "https://worker.example/render"}, clear=False):
            with self.assertRaises(ValueError):
                submit_video_job(prompt="A short film", reference_image="not-an-image")


if __name__ == "__main__":
    unittest.main()
