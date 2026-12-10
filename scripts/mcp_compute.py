"""Small, dependency-free MCP Streamable HTTP client for FMStar.

This module discovers and invokes explicitly configured remote MCP tools. It does
not treat MCP servers as pooled CPU/GPU capacity: compute is available only when
the remote server documents a tool that actually performs the requested work.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request
import uuid


class MCPError(RuntimeError):
    pass


class MCPStreamableHTTPClient:
    def __init__(self, url=None, token=None, timeout=20, headers=None, protocol_version="2025-06-18"):
        self.url = (url or os.getenv("FMSTAR_MCP_COMPUTE_URL") or "").strip()
        self.token = (token or os.getenv("FMSTAR_MCP_COMPUTE_TOKEN") or "").strip()
        self.extra_headers = dict(headers or {})
        allowed_headers = {"authorization", "x-api-key"}
        if any(str(name).lower() not in allowed_headers for name in self.extra_headers):
            raise MCPError("Only provider authentication headers are accepted.")
        if any(not isinstance(value, str) or "\r" in value or "\n" in value for value in self.extra_headers.values()):
            raise MCPError("Provider authentication header values must be safe strings.")
        self.timeout = max(2, min(int(timeout), 90))
        self.session_id = None
        self.protocol_version = str(protocol_version or "2025-06-18")
        self._next_id = 1
        parsed = urllib.parse.urlparse(self.url)
        if parsed.scheme != "https" and parsed.hostname not in ("127.0.0.1", "localhost", "::1"):
            raise MCPError("MCP endpoint must use HTTPS (HTTP is allowed only for localhost).")
        if parsed.scheme not in ("https", "http") or not parsed.netloc:
            raise MCPError("A valid FMSTAR_MCP_COMPUTE_URL is required.")

    def _decode_response(self, body, content_type):
        if not body:
            return None
        if "text/event-stream" in (content_type or "").lower():
            messages = []
            for line in body.decode("utf-8", errors="replace").splitlines():
                if line.startswith("data:"):
                    data = line[5:].strip()
                    if data and data != "[DONE]":
                        try:
                            messages.append(json.loads(data))
                        except json.JSONDecodeError:
                            continue
            return messages[-1] if messages else None
        try:
            return json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise MCPError("MCP server returned an unreadable response.") from exc

    def _post(self, message, notification=False):
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "User-Agent": "FMStar-MCP-Compute/1.0",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        headers.update(self.extra_headers)
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        if self.protocol_version:
            headers["MCP-Protocol-Version"] = self.protocol_version
        req = urllib.request.Request(
            self.url,
            data=json.dumps(message).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                self.session_id = response.headers.get("Mcp-Session-Id") or self.session_id
                body = response.read(2 * 1024 * 1024 + 1)
                if len(body) > 2 * 1024 * 1024:
                    raise MCPError("MCP response exceeded the 2 MiB safety limit.")
                decoded = self._decode_response(body, response.headers.get("Content-Type", ""))
                if notification:
                    return None
                if decoded is None:
                    raise MCPError("MCP server returned no JSON-RPC response.")
                if isinstance(decoded, dict) and decoded.get("error"):
                    error = decoded["error"]
                    raise MCPError(str(error.get("message") or "MCP request failed"))
                if isinstance(decoded, dict) and "result" in decoded:
                    return decoded["result"]
                return decoded
        except urllib.error.HTTPError as exc:
            # A 202 response to a notification is valid for Streamable HTTP.
            if notification and exc.code == 202:
                return None
            detail = exc.read(1200).decode("utf-8", errors="replace")
            raise MCPError(f"MCP HTTP error {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise MCPError(f"MCP connection failed: {exc.reason}") from exc

    def _rpc(self, method, params=None):
        request_id = self._next_id
        self._next_id += 1
        message = {
            "jsonrpc": "2.0",
            "id": request_id,
            "method": method,
            "params": params or {},
        }
        return self._post(message)

    def initialize(self):
        result = self._rpc("initialize", {
            "protocolVersion": self.protocol_version,
            "capabilities": {},
            "clientInfo": {"name": "FMStar", "version": "1.0"},
        })
        self._post({
            "jsonrpc": "2.0",
            "method": "notifications/initialized",
            "params": {},
        }, notification=True)
        return result or {}

    def list_tools(self):
        self.initialize()
        result = self._rpc("tools/list")
        tools = result.get("tools", []) if isinstance(result, dict) else []
        return [
            {
                "name": item.get("name"),
                "description": item.get("description", ""),
                "inputSchema": item.get("inputSchema", {}),
            }
            for item in tools
            if isinstance(item, dict) and item.get("name")
        ]

    def call_tool(self, name, arguments):
        if not isinstance(name, str) or not name.strip():
            raise MCPError("An explicit MCP tool name is required.")
        if not isinstance(arguments, dict):
            raise MCPError("MCP tool arguments must be a JSON object.")
        self.initialize()
        result = self._rpc("tools/call", {
            "name": name.strip(),
            "arguments": arguments,
        })
        if isinstance(result, dict) and result.get("isError"):
            raise MCPError("The configured MCP tool reported an execution error.")
        return result or {}


def discover_compute_tools(provider=None):
    """Discover an explicitly selected provider; discovery never starts a job."""
    if provider:
        from scripts.provider_auth import ProviderAuthError, resolve_mcp_provider
        try:
            config = resolve_mcp_provider(provider)
        except ProviderAuthError as exc:
            raise MCPError(str(exc)) from exc
        if not config.configured:
            return {
                "configured": False,
                "provider": config.provider,
                "tools": [],
                "note": "Provider credentials are not configured in the server environment.",
            }
        client = MCPStreamableHTTPClient(url=config.url, headers=config.headers)
        tools = client.list_tools()
        return {
            "configured": True,
            "provider": config.provider,
            "tools": tools,
            "note": "Tool discovery only; no compute or media job was started.",
        }
    url = (os.getenv("FMSTAR_MCP_COMPUTE_URL") or "").strip()
    if not url:
        return {"configured": False, "tools": [], "note": "No remote MCP compute endpoint configured."}
    client = MCPStreamableHTTPClient(url=url)
    tools = client.list_tools()
    return {"configured": True, "tools": tools, "note": "Tool discovery only; no compute job was started."}


if __name__ == "__main__":
    try:
        print(json.dumps(discover_compute_tools(), ensure_ascii=False, indent=2))
    except MCPError as exc:
        raise SystemExit(f"MCP discovery failed: {exc}")
