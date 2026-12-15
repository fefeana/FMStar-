import importlib
import os
import unittest
from unittest.mock import patch

from scripts.provider_auth import ProviderAuthError, provider_status, resolve_mcp_provider


class ProviderAuthTests(unittest.TestCase):
    def test_server_config_prefers_omniroot_and_keeps_omniroute_aliases(self):
        import backend.server_config as server_config
        values = {
            "OMNIROOT_BASE_URL": "https://primary.example/v1",
            "OMNIROOT_API_KEY": "primary-secret",
            "OMNIROOT_MODEL": "primary-model",
            "OMNIROUTE_BASE_URL": "https://legacy.example/v1",
            "OMNIROUTE_API_KEY": "legacy-secret",
            "OMNIROUTE_MODEL": "legacy-model",
        }
        with patch.dict(os.environ, values, clear=True):
            importlib.reload(server_config)
            self.assertEqual(server_config.OMNIROOT_BASE_URL, values["OMNIROOT_BASE_URL"])
            self.assertEqual(server_config.OMNIROOT_API_KEY, values["OMNIROOT_API_KEY"])
            self.assertEqual(server_config.OMNIROOT_MODEL, values["OMNIROOT_MODEL"])
            self.assertEqual(server_config.OMNIROUTE_BASE_URL, values["OMNIROOT_BASE_URL"])
            self.assertEqual(server_config.OMNIROUTE_API_KEY, values["OMNIROOT_API_KEY"])
            self.assertEqual(server_config.DEFAULT_CHAT_MODEL, values["OMNIROOT_MODEL"])

    def test_server_config_accepts_legacy_omniroute_environment(self):
        import backend.server_config as server_config
        values = {
            "OMNIROUTE_BASE_URL": "https://legacy.example/v1",
            "OMNIROUTE_API_KEY": "legacy-secret",
            "OMNIROUTE_MODEL": "legacy-model",
        }
        with patch.dict(os.environ, values, clear=True):
            importlib.reload(server_config)
            self.assertEqual(server_config.OMNIROOT_BASE_URL, values["OMNIROUTE_BASE_URL"])
            self.assertEqual(server_config.OMNIROOT_API_KEY, values["OMNIROUTE_API_KEY"])
            self.assertEqual(server_config.OMNIROOT_MODEL, values["OMNIROUTE_MODEL"])
        importlib.reload(server_config)

    def test_munsit_requires_server_side_oauth_access_token(self):
        config = resolve_mcp_provider("munsit", {})
        self.assertFalse(config.configured)
        self.assertEqual(config.headers, {})
        self.assertIn("mcp.munsit.com", config.url)

    def test_provider_secret_is_only_returned_as_auth_header(self):
        config = resolve_mcp_provider("munsit", {"FMSTAR_MUNSIT_MCP_ACCESS_TOKEN": "test-oauth-token"})
        self.assertTrue(config.configured)
        self.assertEqual(config.headers["Authorization"], "Bearer test-oauth-token")
        self.assertNotIn("test-oauth-token", repr(config))

    def test_rejects_unapproved_host_and_plain_http(self):
        for url in ("https://evil.example/mcp", "http://mcp.munsit.com/mcp", "https://mcp.munsit.com/other"):
            with self.subTest(url=url), self.assertRaises(ProviderAuthError):
                resolve_mcp_provider("munsit", {"FMSTAR_MUNSIT_MCP_URL": url})

    def test_status_never_exposes_secret(self):
        status = provider_status({"FMSTAR_VIDEO_RENDER_TOKEN": "secret-token"})
        self.assertTrue(status["video_render"]["configured"])
        self.assertNotIn("secret-token", repr(status))


if __name__ == "__main__":
    unittest.main()
