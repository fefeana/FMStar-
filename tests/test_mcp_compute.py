import json
import os
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

from scripts.mcp_compute import MCPError, MCPStreamableHTTPClient, discover_compute_tools


class MCPComputeClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.requests = []
        cls.auth_headers = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
                MCPComputeClientTests.requests.append((payload, self.headers.get("Mcp-Session-Id")))
                MCPComputeClientTests.auth_headers.append((self.headers.get("Authorization"), self.headers.get("x-api-key")))
                if payload.get("method") == "initialize":
                    response = {"jsonrpc": "2.0", "id": payload["id"], "result": {"protocolVersion": "2025-11-25", "capabilities": {"tools": {}}, "serverInfo": {"name": "test-compute", "version": "1"}}}
                elif payload.get("method") == "tools/list":
                    response = {"jsonrpc": "2.0", "id": payload["id"], "result": {"tools": [{"name": "render_video", "description": "Render a video job", "inputSchema": {"type": "object", "properties": {"prompt": {"type": "string"}}}}]}}
                elif payload.get("method") == "tools/call":
                    response = {"jsonrpc": "2.0", "id": payload["id"], "result": {"content": [{"type": "text", "text": "job-123"}]}}
                else:
                    response = {"jsonrpc": "2.0", "id": payload.get("id"), "result": {}}
                body = json.dumps(response).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Mcp-Session-Id", "test-session")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        cls.server = HTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/mcp"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def test_discovers_tools_without_invoking(self):
        self.requests.clear()
        client = MCPStreamableHTTPClient(url=self.url)
        tools = client.list_tools()
        self.assertEqual([item["name"] for item in tools], ["render_video"])
        methods = [item[0].get("method") for item in self.requests]
        self.assertIn("initialize", methods)
        self.assertIn("tools/list", methods)
        self.assertNotIn("tools/call", methods)

    def test_calls_only_explicitly_named_tool(self):
        self.requests.clear()
        client = MCPStreamableHTTPClient(url=self.url)
        result = client.call_tool("render_video", {"prompt": "A test clip"})
        self.assertEqual(result["content"][0]["text"], "job-123")
        call = [item[0] for item in self.requests if item[0].get("method") == "tools/call"][-1]
        self.assertEqual(call["params"]["name"], "render_video")
        self.assertEqual(call["params"]["arguments"]["prompt"], "A test clip")

    def test_sends_explicit_provider_auth_header(self):
        self.auth_headers.clear()
        client = MCPStreamableHTTPClient(url=self.url, headers={"x-api-key": "test-provider-key"})
        client.list_tools()
        self.assertTrue(self.auth_headers)
        self.assertEqual(self.auth_headers[-1][1], "test-provider-key")

    def test_rejects_unapproved_auth_headers_and_crlf(self):
        with self.assertRaises(MCPError):
            MCPStreamableHTTPClient(url=self.url, headers={"X-FMStar-Admin": "no"})
        with self.assertRaises(MCPError):
            MCPStreamableHTTPClient(url=self.url, headers={"Authorization": "Bearer ok\\r\\nX-Evil: yes"})

    def test_rejects_remote_http_endpoint(self):
        with self.assertRaises(MCPError):
            MCPStreamableHTTPClient(url="http://example.com/mcp")

    def test_discovery_reports_unconfigured_without_network(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("FMSTAR_MCP_COMPUTE_URL", None)
            self.assertFalse(discover_compute_tools()["configured"])


if __name__ == "__main__":
    unittest.main()
