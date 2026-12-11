import os
from pathlib import Path
import unittest
from unittest.mock import patch

import server_3000


class DeploymentContractTests(unittest.TestCase):
    def test_github_pages_origin_is_allowed(self):
        self.assertEqual(
            server_3000.resolve_cors_origin("https://fefeana.github.io"),
            "https://fefeana.github.io",
        )

    def test_unlisted_remote_origin_is_not_reflected_or_replaced(self):
        self.assertEqual(
            server_3000.resolve_cors_origin("https://attacker.example"),
            "",
        )

    def test_additional_origin_can_be_configured(self):
        with patch.dict(os.environ, {"ALLOWED_ORIGINS": "https://preview.example"}):
            self.assertEqual(
                server_3000.resolve_cors_origin("https://preview.example"),
                "https://preview.example",
            )

    def test_render_host_is_normalized_to_mcp_endpoint(self):
        with patch.dict(os.environ, {"FMSTAR_MCP_GATEWAY_URL": "fmstar-mcp-gateway.onrender.com"}):
            self.assertEqual(
                server_3000.resolve_mcp_gateway_url(),
                "https://fmstar-mcp-gateway.onrender.com/mcp",
            )

    def test_huggingface_space_uses_same_origin_api(self):
        html = Path("index.html").read_text(encoding="utf-8")
        self.assertIn('window.location.hostname.endsWith(".hf.space")', html)
        self.assertIn('isHuggingFaceSpace ? ""', html)

    def test_existing_mcp_endpoint_is_preserved(self):
        with patch.dict(os.environ, {"FMSTAR_MCP_GATEWAY_URL": "https://gateway.example/mcp"}):
            self.assertEqual(
                server_3000.resolve_mcp_gateway_url(),
                "https://gateway.example/mcp",
            )


if __name__ == "__main__":
    unittest.main()
