import unittest
from unittest.mock import patch

from scripts import music_generation


class OmniRootMusicTests(unittest.TestCase):
    def test_catalog_prefers_suno_then_lyria_and_music_models(self):
        catalog = {"data": [
            {"id": "google/gemini-2.5-flash", "capabilities": ["text", "chat"]},
            {"id": "google/lyria-3-pro-preview", "output_modalities": ["audio"]},
            {"id": "kie/suno-v4.0", "type": "music"},
            {"id": "fal-ai/ace-step", "type": "music"},
        ]}
        with patch.object(music_generation, "_request", return_value=(catalog, {})):
            self.assertEqual(
                music_generation._model_from_catalog("https://omni.example/v1", "secret"),
                "kie/suno-v4.0",
            )

    def test_submit_music_posts_to_music_endpoint_and_returns_playable_audio(self):
        captured = {"calls": []}
        def fake_request(url, key, payload=None, timeout=180):
            captured["calls"].append({"url": url, "key": key, "payload": payload, "timeout": timeout})
            captured.update(url=url, key=key, payload=payload, timeout=timeout)
            if payload is None:
                return {"data": [{"id": "kie/suno-v4.0", "type": "music"}]}, {}
            return {"data": [{"b64_json": "QUJD", "format": "mp3"}]}, {"X-OmniRoute-Response-Cost": "0.02"}

        with patch.object(music_generation, "_config", return_value=("https://omni.example/v1", "secret")):
            with patch.object(music_generation, "_request", side_effect=fake_request):
                result = music_generation.submit_music("Arabic pop song with oud", duration=30)

        self.assertEqual(captured["calls"][0]["url"], "https://omni.example/v1/models")
        self.assertIsNone(captured["calls"][0]["payload"])
        self.assertEqual(captured["url"], "https://omni.example/v1/music/generations")
        self.assertEqual(captured["payload"]["model"], "kie/suno-v4.0")
        self.assertIn("Arabic pop song with oud", captured["payload"]["prompt"])
        self.assertEqual(result["audio_data_url"], "data:audio/mpeg;base64,QUJD")
        self.assertEqual(result["cost_usd"], "0.02")


if __name__ == "__main__":
    unittest.main()
