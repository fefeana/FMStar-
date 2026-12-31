"""Static contract tests for the Cloudflare Worker entrypoint and Wrangler config."""

from pathlib import Path
import re
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKER_PATH = ROOT / "worker" / "index.js"
WRANGLER_PATH = ROOT / "wrangler.toml"


class WorkerRoutingContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.worker = WORKER_PATH.read_text(encoding="utf-8")
        cls.config = tomllib.loads(WRANGLER_PATH.read_text(encoding="utf-8"))

    def test_wranger_entrypoint_and_kv_binding(self):
        self.assertEqual(self.config["name"], "fmstar-claude")
        self.assertEqual(self.config["main"], "worker/index.js")
        self.assertRegex(self.config["compatibility_date"], r"^20\d{2}-\d{2}-\d{2}$")
        namespaces = self.config.get("kv_namespaces", [])
        self.assertTrue(any(
            item.get("binding") == "FMSTAR_KV"
            and item.get("id") == "d6fc367f93e848c09a895b367f4001b3"
            for item in namespaces
        ))

    def test_required_worker_export_and_kv_binding(self):
        self.assertRegex(self.worker, r"export\s+default\s*\{")
        self.assertIn("env.FMSTAR_KV.get(", self.worker)
        self.assertIn("env.FMSTAR_KV.put(", self.worker)
        self.assertNotRegex(self.worker, r"env\.KV\b")

    def test_health_and_root_routes(self):
        self.assertIn('path === "/" && request.method === "GET"', self.worker)
        self.assertIn('Response.redirect("https://fefeana.github.io/FMStar-/", 302)', self.worker)
        self.assertIn('path === "/health" && request.method === "GET"', self.worker)
        self.assertIn('return json({ status: "online", service: "FMStar Claude" }, 200);', self.worker)

    def test_existing_api_routes_are_preserved(self):
        self.assertIn('path === "/api/v1/studio/generate"', self.worker)
        self.assertIn('path === "/api/generate"', self.worker)
        self.assertIn('path.match(/^\\/api\\/v1\\/tasks\\/([^/]+)$/)', self.worker)
        self.assertIn('path === "/api/v1/bridge/run"', self.worker)

    def test_omniroute_has_timeout_and_safe_failure_handling(self):
        self.assertIn('signal: AbortSignal.timeout(15000)', self.worker)
        self.assertIn('throw new Error("OmniRoute connection failed")', self.worker)
        self.assertIn('path === "/health/upstream"', self.worker)
        self.assertIn('baseUrl + "/healthz"', self.worker)

    def test_original_frontend_is_preserved(self):
        self.assertTrue((ROOT / "index.html").is_file())
        self.assertGreater((ROOT / "index.html").stat().st_size, 1000)


if __name__ == "__main__":
    unittest.main()
