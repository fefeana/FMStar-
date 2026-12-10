import json
import os
import unittest
from unittest.mock import patch

import mcp_gateway_server as gateway


class GatewayTests(unittest.TestCase):
    def test_initialize_and_tools_list(self):
        init = gateway._rpc({
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-06-18"},
        })
        self.assertEqual(init["result"]["serverInfo"]["name"], "FMStar MCP Gateway")
        listed = gateway._rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = {item["name"] for item in listed["result"]["tools"]}
        self.assertIn("discover_upstream_tools", names)
        self.assertIn("call_readonly_documentation_tool", names)

    def test_notification_has_no_response(self):
        self.assertIsNone(gateway._rpc({"jsonrpc": "2.0", "method": "notifications/initialized"}))

    def test_unknown_method_is_rejected(self):
        result = gateway._rpc({"jsonrpc": "2.0", "id": 3, "method": "arbitrary/method"})
        self.assertEqual(result["error"]["code"], -32601)

    def test_discovery_uses_only_fixed_upstream(self):
        with patch.object(gateway, "_discover", return_value={"connected": True, "tools": []}) as discover:
            gateway._rpc({
                "jsonrpc": "2.0", "id": 4, "method": "tools/call",
                "params": {"name": "discover_upstream_tools", "arguments": {"upstream": "context7"}},
            })
            discover.assert_called_once_with("context7")

    def test_unknown_upstream_is_rejected(self):
        with patch.object(gateway, "_discover", side_effect=ValueError("Unknown upstream")):
            result = gateway._rpc({
                "jsonrpc": "2.0", "id": 5, "method": "tools/call",
                "params": {"name": "discover_upstream_tools", "arguments": {"upstream": "attacker.example"}},
            })
        self.assertTrue(result["result"]["isError"])

    def test_omniroute_client_uses_server_side_bearer_token_and_legacy_protocol(self):
        with patch.dict(os.environ, {"OMNIROUTE_MCP_TOKEN": "test-token"}):
            with patch.object(gateway, "MCPStreamableHTTPClient") as client:
                gateway._upstream_client("omniroute", timeout=9)
                kwargs = client.call_args.kwargs
                self.assertEqual(kwargs["token"], "test-token")
                self.assertEqual(kwargs["protocol_version"], "2025-03-26")
                self.assertEqual(kwargs["url"], gateway.UPSTREAMS["omniroute"])

    def test_21st_client_uses_x_api_key_without_exposing_it(self):
        with patch.dict(os.environ, {"FMSTAR_21ST_MCP_API_KEY": "test-21st-key"}):
            with patch.object(gateway, "MCPStreamableHTTPClient") as client:
                gateway._upstream_client("21st", timeout=9)
                self.assertEqual(client.call_args.kwargs["headers"], {"x-api-key": "test-21st-key"})

    def test_omniroute_mutating_or_paid_tools_are_not_allowed(self):
        for tool_name in ("omniroute_route_request", "omniroute_switch_combo", "omniroute_create_combo"):
            with self.subTest(tool_name=tool_name):
                result = gateway._rpc({
                    "jsonrpc": "2.0", "id": 7, "method": "tools/call",
                    "params": {
                        "name": "call_readonly_documentation_tool",
                        "arguments": {"upstream": "omniroute", "tool_name": tool_name, "arguments": {}},
                    },
                })
                self.assertTrue(result["result"]["isError"])

    def test_write_capable_or_unlisted_tools_are_blocked(self):
        result = gateway._rpc({
            "jsonrpc": "2.0", "id": 6, "method": "tools/call",
            "params": {
                "name": "call_readonly_documentation_tool",
                "arguments": {
                    "upstream": "context7", "tool_name": "delete_everything",
                    "arguments": {},
                },
            },
        })
        self.assertTrue(result["result"]["isError"])


if __name__ == "__main__":
    unittest.main()
