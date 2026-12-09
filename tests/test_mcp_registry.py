import json
import unittest
from pathlib import Path


class MCPRegistryTests(unittest.TestCase):
    def test_public_free_endpoints_are_https_and_have_no_inline_secrets(self):
        config = json.loads(Path("mcp.json").read_text(encoding="utf-8"))
        servers = config["mcpServers"]
        expected = {
            "context7": "https://mcp.context7.com/mcp",
            "microsoft-learn": "https://learn.microsoft.com/api/mcp",
            "cloudflare-docs": "https://docs.mcp.cloudflare.com/mcp",
            "deepwiki": "https://mcp.deepwiki.com/mcp",
        }
        for name, url in expected.items():
            with self.subTest(server=name):
                self.assertEqual(servers[name]["url"], url)
                self.assertTrue(url.startswith("https://"))
                self.assertNotIn("token=", url.lower())
                self.assertNotIn("key=", url.lower())

    def test_private_integrations_remain_local_placeholders(self):
        config = json.loads(Path("mcp.json").read_text(encoding="utf-8"))
        servers = config["mcpServers"]
        self.assertEqual(servers["github-mcp"]["env"]["GITHUB_PERSONAL_ACCESS_TOKEN"],
                         "SET_IN_LOCAL_MCP_CONFIG_ONLY")
        self.assertEqual(servers["supabase-mcp"]["env"]["SUPABASE_SERVICE_ROLE_KEY"],
                         "SET_IN_LOCAL_MCP_CONFIG_ONLY")


if __name__ == "__main__":
    unittest.main()
