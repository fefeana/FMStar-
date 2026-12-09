#!/usr/bin/env python3
"""Read-only smoke test for FMStar's public, no-key remote MCP endpoints.

Only performs initialize, notifications/initialized, and tools/list.
Never calls a remote tool or starts a generation job.
"""
import json
import sys
import urllib.error
import urllib.request

ENDPOINTS = {
    "context7": "https://mcp.context7.com/mcp",
    "microsoft-learn": "https://learn.microsoft.com/api/mcp",
    "cloudflare-docs": "https://docs.mcp.cloudflare.com/mcp",
    "deepwiki": "https://mcp.deepwiki.com/mcp",
}
PROTOCOL_VERSION = "2025-06-18"
TIMEOUT_SECONDS = 15
MAX_RESPONSE_BYTES = 2 * 1024 * 1024


def _read_json_rpc(response):
    body = response.read(MAX_RESPONSE_BYTES + 1)
    if len(body) > MAX_RESPONSE_BYTES:
        raise RuntimeError("response exceeded 2 MiB")
    content_type = response.headers.get("Content-Type", "").lower()
    if "text/event-stream" in content_type:
        messages = []
        for line in body.decode("utf-8", "replace").splitlines():
            if line.startswith("data:"):
                raw = line[5:].strip()
                if raw and raw != "[DONE]":
                    try:
                        messages.append(json.loads(raw))
                    except json.JSONDecodeError:
                        continue
        if not messages:
            raise RuntimeError("empty MCP event stream")
        return messages[-1]
    if not body:
        return None
    return json.loads(body.decode("utf-8"))


def _post(url, payload, session_id=None, notification=False):
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "User-Agent": "FMStar-MCP-Remote-Smoke/1.0",
        "MCP-Protocol-Version": PROTOCOL_VERSION,
    }
    if session_id:
        headers["Mcp-Session-Id"] = session_id
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        response = urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS)
    except urllib.error.HTTPError as exc:
        if notification and exc.code == 202:
            return None, session_id
        detail = exc.read(800).decode("utf-8", "replace")
        raise RuntimeError(f"HTTP {exc.code}: {detail[:300]}") from exc
    with response:
        result = _read_json_rpc(response)
        return result, response.headers.get("Mcp-Session-Id") or session_id


def probe(name, url):
    init, session_id = _post(url, {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {},
            "clientInfo": {"name": "FMStar", "version": "1.0"},
        },
    })
    if not isinstance(init, dict) or init.get("error"):
        raise RuntimeError(f"initialize failed: {init}")
    negotiated = (init.get("result") or {}).get("protocolVersion")
    if not negotiated:
        raise RuntimeError("initialize response omitted protocolVersion")

    _post(url, {
        "jsonrpc": "2.0",
        "method": "notifications/initialized",
        "params": {},
    }, session_id=session_id, notification=True)

    listed, session_id = _post(url, {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/list",
        "params": {},
    }, session_id=session_id)
    if not isinstance(listed, dict) or listed.get("error"):
        raise RuntimeError(f"tools/list failed: {listed}")
    tools = (listed.get("result") or {}).get("tools")
    if not isinstance(tools, list):
        raise RuntimeError("tools/list response omitted tools array")
    names = [item.get("name") for item in tools if isinstance(item, dict)]
    return negotiated, names


def main():
    successes = 0
    failures = 0
    for name, url in ENDPOINTS.items():
        try:
            version, tools = probe(name, url)
            successes += 1
            print(f"PASS {name}: protocol={version}, tools={len(tools)}")
            for tool_name in tools[:8]:
                print(f"  - {tool_name}")
        except Exception as exc:
            failures += 1
            print(f"FAIL {name}: {type(exc).__name__}: {exc}")
    print(f"\nMCP smoke summary: {successes}/{len(ENDPOINTS)} connected; {failures} failed.")
    # Require every configured public endpoint to answer; this workflow is
    # separate from the main build/test gate so a third-party outage cannot
    # block FMStar's application CI.
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
