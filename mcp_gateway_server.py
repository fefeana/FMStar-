#!/usr/bin/env python3
"""FMStar read-only MCP gateway.

Hosts a small Streamable HTTP MCP endpoint and exposes a strict allowlist of
read-only documentation tools from public upstream MCP servers. It never
accepts arbitrary upstream URLs and never forwards unapproved tool names.
"""
import json
import os
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from scripts.mcp_compute import MCPError, MCPStreamableHTTPClient

HOST = "0.0.0.0"
PORT = int(os.getenv("PORT", "10000"))
MAX_BODY = 32768
MAX_OUTPUT = 1024 * 1024
RATE_LIMIT = 60
RATE_WINDOW = 60
_PROTOCOL = "2025-06-18"

UPSTREAMS = {
    "context7": "https://mcp.context7.com/mcp",
    "microsoft-learn": "https://learn.microsoft.com/api/mcp",
    "cloudflare-docs": "https://docs.mcp.cloudflare.com/mcp",
    "deepwiki": "https://mcp.deepwiki.com/mcp",
    "21st": "https://21st.dev/api/mcp",
    "google-developer-knowledge": "https://developerknowledge.googleapis.com/mcp",
    "omniroute": "https://omniroute-1fuz.onrender.com/api/mcp/stream",
}
READ_ONLY_TOOLS = {
    "context7": {"resolve-library-id", "query-docs"},
    "microsoft-learn": {
        "microsoft_docs_search", "microsoft_code_sample_search",
        "microsoft_docs_fetch",
    },
    "cloudflare-docs": {
        "search_cloudflare_documentation", "migrate_pages_to_workers_guide",
    },
    "deepwiki": {
        "ask_wiki_question", "read_wiki_contents", "read_wiki_structure",
    },
    # Discovery is enabled for these providers; execution stays disabled until
    # individual read-only tool names and schemas have been reviewed.
    "21st": set(),
    "google-developer-knowledge": set(),
    "omniroute": {
        "omniroute_get_health", "omniroute_list_combos", "omniroute_check_quota",
        "omniroute_cost_report", "omniroute_list_models_catalog",
        "omniroute_get_provider_metrics", "omniroute_best_combo_for_task",
        "omniroute_explain_route", "omniroute_tool_search",
        "omniroute_cache_stats", "omniroute_compression_status",
    },
}
_rate_lock = threading.Lock()
_rate_state = {}


def _rate_allowed(key):
    now = time.monotonic()
    with _rate_lock:
        count, started = _rate_state.get(key, (0, now))
        if now - started >= RATE_WINDOW:
            count, started = 0, now
        count += 1
        _rate_state[key] = (count, started)
        if len(_rate_state) > 2000:
            for old_key, (_, old_started) in list(_rate_state.items()):
                if now - old_started >= RATE_WINDOW:
                    _rate_state.pop(old_key, None)
        return count <= RATE_LIMIT


def _json_result(value):
    encoded = json.dumps(value, ensure_ascii=False)
    if len(encoded.encode("utf-8")) > MAX_OUTPUT:
        raise ValueError("Gateway result exceeded the 1 MiB safety limit.")
    return encoded


def _tool_definitions():
    return [
        {
            "name": "list_upstream_servers",
            "description": "List the fixed public MCP documentation servers connected to FMStar. Read-only.",
            "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        },
        {
            "name": "discover_upstream_tools",
            "description": "Discover tools exposed by one approved public MCP server. This does not execute any upstream tool.",
            "inputSchema": {
                "type": "object",
                "properties": {"upstream": {"type": "string", "enum": list(UPSTREAMS)}},
                "required": ["upstream"],
                "additionalProperties": False,
            },
        },
        {
            "name": "call_readonly_documentation_tool",
            "description": "Call an explicitly allowlisted read-only documentation tool on Context7, Microsoft Learn, Cloudflare Docs, or DeepWiki.",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "upstream": {"type": "string", "enum": list(READ_ONLY_TOOLS)},
                    "tool_name": {"type": "string"},
                    "arguments": {"type": "object"},
                },
                "required": ["upstream", "tool_name", "arguments"],
                "additionalProperties": False,
            },
        },
    ]


def _upstream_client(upstream, timeout):
    if upstream == "omniroute":
        token = (os.getenv("OMNIROUTE_MCP_TOKEN") or "").strip()
        return MCPStreamableHTTPClient(
            url=UPSTREAMS[upstream], token=token, timeout=timeout,
            protocol_version="2025-03-26",
        )
    if upstream == "21st":
        api_key = (os.getenv("FMSTAR_21ST_MCP_API_KEY") or "").strip()
        headers = {"x-api-key": api_key} if api_key else {}
        return MCPStreamableHTTPClient(url=UPSTREAMS[upstream], timeout=timeout, headers=headers)
    return MCPStreamableHTTPClient(url=UPSTREAMS[upstream], timeout=timeout)


def _discover(upstream):
    if upstream not in UPSTREAMS:
        raise ValueError("Unknown upstream server.")
    client = _upstream_client(upstream, timeout=10)
    tools = client.list_tools()
    clean = []
    for item in tools[:100]:
        clean.append({
            "name": str(item.get("name", ""))[:120],
            "description": str(item.get("description", ""))[:600],
            "inputSchema": item.get("inputSchema", {}),
        })
    return {"upstream": upstream, "connected": True, "tool_count": len(clean), "tools": clean}


def _call_readonly(upstream, tool_name, arguments):
    if upstream not in READ_ONLY_TOOLS or tool_name not in READ_ONLY_TOOLS[upstream]:
        raise ValueError("Tool is not on the read-only allowlist.")
    if not isinstance(arguments, dict):
        raise ValueError("Tool arguments must be an object.")
    client = _upstream_client(upstream, timeout=15)
    result = client.call_tool(tool_name, arguments)
    # Bound the returned payload before it reaches the caller.
    _json_result(result)
    return {"upstream": upstream, "tool": tool_name, "result": result}


def _text_content(value):
    return [{"type": "text", "text": _json_result(value)}]


def _rpc(payload):
    if not isinstance(payload, dict) or payload.get("jsonrpc") != "2.0":
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid JSON-RPC request"}}
    method = payload.get("method")
    request_id = payload.get("id")
    params = payload.get("params") or {}
    if method == "notifications/initialized":
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0", "id": request_id,
            "result": {
                "protocolVersion": _PROTOCOL,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "FMStar MCP Gateway", "version": "1.0.0"},
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": request_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": request_id, "result": {"tools": _tool_definitions()}}
    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        try:
            if name == "list_upstream_servers":
                value = {"servers": [{"name": key, "url": url} for key, url in UPSTREAMS.items()]}
            elif name == "discover_upstream_tools":
                value = _discover(args.get("upstream"))
            elif name == "call_readonly_documentation_tool":
                value = _call_readonly(args.get("upstream"), args.get("tool_name"), args.get("arguments"))
            else:
                return {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32601, "message": "Tool not found"}}
            return {"jsonrpc": "2.0", "id": request_id, "result": {"content": _text_content(value), "structuredContent": value}}
        except (ValueError, MCPError) as exc:
            return {"jsonrpc": "2.0", "id": request_id, "result": {"isError": True, "content": [{"type": "text", "text": str(exc)[:800]}]}}
        except Exception:
            return {"jsonrpc": "2.0", "id": request_id, "result": {"isError": True, "content": [{"type": "text", "text": "Upstream MCP request failed safely."}]}}
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32601, "message": "Method not found"}}


class Handler(BaseHTTPRequestHandler):
    server_version = "FMStarMCPGateway/1.0"

    def log_message(self, *_args):
        pass

    def _send(self, code, value):
        body = json.dumps(value, ensure_ascii=False).encode("utf-8") if value is not None else b""
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"status": "ok", "service": "fmstar-mcp-gateway", "upstreams": len(UPSTREAMS)})
        else:
            self._send(404, {"error": "not_found"})

    def do_POST(self):
        if self.path != "/mcp":
            self._send(404, {"error": "not_found"})
            return
        expected_token = (os.getenv("FMSTAR_MCP_GATEWAY_TOKEN") or "").strip()
        if expected_token:
            supplied = (self.headers.get("Authorization") or "").removeprefix("Bearer ").strip()
            if not secrets.compare_digest(supplied, expected_token):
                self._send(401, {"error": "unauthorized"})
                return
        client_ip = self.client_address[0] if self.client_address else "unknown"
        if not _rate_allowed(client_ip):
            self._send(429, {"error": "rate_limited"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send(400, {"error": "invalid_content_length"})
            return
        if length <= 0 or length > MAX_BODY:
            self._send(413, {"error": "payload_too_large"})
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            response = _rpc(payload)
            if response is None:
                self._send(202, None)
            else:
                self._send(200, response)
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send(400, {"error": "invalid_json"})
        except Exception:
            self._send(500, {"error": "gateway_error"})


if __name__ == "__main__":
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()
