import unittest
from unittest.mock import patch

from scripts import mcp_brain


class FakeMCPClient:
    def __init__(self, *args, **kwargs):
        self.calls = []

    def list_tools(self):
        return [
            {"name": "discover_upstream_tools"},
            {"name": "call_readonly_documentation_tool"},
        ]

    def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        if name == "discover_upstream_tools":
            return {"tools": [{
                "name": "search_docs",
                "description": "Search documentation",
                "inputSchema": {
                    "type": "object",
                    "properties": {"query": {"type": "string"}},
                    "required": ["query"],
                    "additionalProperties": False,
                },
            }]}
        if name == "call_readonly_documentation_tool":
            return {"content": [{"type": "text", "text": "grounded result"}]}
        raise AssertionError("unexpected MCP tool")


class MCPBrainTests(unittest.TestCase):
    def test_tool_selection_is_validated_and_readonly(self):
        fake = FakeMCPClient()
        planned = {
            "ok": True,
            "degraded": False,
            "preview": '{"tool_name":"search_docs","arguments":{"query":"MCP auth"},"reason":"search"}',
        }
        with patch.object(mcp_brain, "_gateway_client", return_value=fake), \
             patch("server_3000._omniroute_chat", return_value=planned):
            result = mcp_brain.run_mcp_brain("Find MCP auth guidance", "context7")
        self.assertTrue(result["ok"])
        self.assertEqual(result["tool_name"], "search_docs")
        self.assertEqual(fake.calls[-1][0], "call_readonly_documentation_tool")

    def test_unknown_tool_is_rejected_before_call(self):
        fake = FakeMCPClient()
        with patch.object(mcp_brain, "_gateway_client", return_value=fake):
            with self.assertRaises(mcp_brain.MCPBrainError):
                mcp_brain.run_mcp_brain("Find docs", "context7", tool_name="delete_everything")
        self.assertEqual(len(fake.calls), 1)  # discovery only

    def test_required_arguments_are_enforced(self):
        schema = {"type": "object", "required": ["query"], "properties": {"query": {"type": "string"}}}
        with self.assertRaises(mcp_brain.MCPBrainError):
            mcp_brain._validate_arguments({}, schema)

    def test_invalid_upstream_identifier_is_rejected(self):
        with self.assertRaises(mcp_brain.MCPBrainError):
            mcp_brain.run_mcp_brain("Find docs", "https://evil.example/mcp")


if __name__ == "__main__":
    unittest.main()
