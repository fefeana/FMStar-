import unittest
from scripts.provider_auth import ProviderAuthError, provider_status, resolve_mcp_provider


class ProviderAuthTests(unittest.TestCase):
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
