"""Browser smoke test for the existing FMStar index.html interface.

Provider responses are mocked: this validates the UI contract and browser
behavior, not live media generation or external provider availability.
"""
import base64
import json
import tempfile
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright


REPO_ROOT = Path(__file__).resolve().parents[1]
INDEX_HTML = REPO_ROOT / "index.html"
API_ORIGIN = "https://fmstar-ai-studio.onrender.com"

TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/"
    "l9sAAAAASUVORK5CYII="
)


class FMStarBrowserSmokeTests(unittest.TestCase):
    def test_main_studio_ui_and_video_request_flow(self):
        self.assertTrue(INDEX_HTML.is_file(), "root index.html must remain the main UI")
        status_calls = []
        generation_requests = []
        page_errors = []

        def mock_api(route):
            path = route.request.url.removeprefix(API_ORIGIN)
            if path == "/api/v1/audio/status":
                status_calls.append(path)
                route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps({
                        "ok": True,
                        "providers": {
                            "speech": {
                                "vibevoice": {"configured": False},
                                "elevenlabs": {"configured": False},
                            },
                            "music": {"configured": False},
                            "sound_effects": {"configured": False},
                            "video": {"configured": False},
                        },
                    }),
                )
                return
            if path == "/api/v1/studio/generate":
                payload = json.loads(route.request.post_data or "{}")
                generation_requests.append(payload)
                route.fulfill(
                    status=200,
                    content_type="application/json",
                    body=json.dumps({
                        "ok": True,
                        "degraded": True,
                        "status": "plan_only",
                        "preview": "خطة إنتاج تجريبية للمشاهد.",
                        "note": "Mock response only; no real video was generated.",
                    }),
                )
                return
            route.fulfill(status=404, body="not found")

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 390, "height": 844})
            page.on("pageerror", lambda error: page_errors.append(str(error)))
            page.route("https://**", lambda route: route.abort())
            page.route(API_ORIGIN + "/**", mock_api)
            page.goto(INDEX_HTML.as_uri(), wait_until="domcontentloaded")

            self.assertEqual(page.title(), "Star FM | AI Studio")
            self.assertEqual(page.locator("#fmstarAudioProviderStatus").count(), 1)
            page.locator("#fmstarAudioProviderStatus").wait_for()
            page.get_by_text("VibeVoice: غير مربوط", exact=False).wait_for(timeout=10000)
            page.locator('.tool-chip[data-tool="فيديو"]').click()
            page.locator("#promptInput").fill("قصة قصيرة عن طفل يكتشف عالماً سحرياً")

            with tempfile.NamedTemporaryFile(suffix=".png") as image_file:
                image_file.write(TINY_PNG)
                image_file.flush()
                page.locator("#fmstarReferenceImage").set_input_files(image_file.name)
                page.locator("#fmstarReferencePreview:not(.hidden)").wait_for()
                page.locator("#generateBtn").click()
                page.get_by_text("اكتملت خطة الإنتاج", exact=False).wait_for(timeout=10000)

            self.assertEqual(len(status_calls), 1, "provider status should be fetched once")
            self.assertEqual(len(generation_requests), 1)
            sent = generation_requests[0]
            self.assertEqual(sent.get("mode"), "فيديو")
            self.assertTrue(sent.get("prompt"))
            self.assertTrue((sent.get("reference_image") or "").startswith("data:image/png;base64,"))
            self.assertEqual(sent.get("aspect_ratio"), "9:16")
            self.assertEqual(sent.get("resolution"), "1080p")
            self.assertIn("audio", sent)
            self.assertIn("خطة الإنتاج فقط", page.locator("#resultBox").inner_text())
            self.assertEqual(page.locator("#resultBox video").count(), 0)
            self.assertEqual(page_errors, [], "the page must not throw uncaught JavaScript errors")
            browser.close()


if __name__ == "__main__":
    unittest.main()
