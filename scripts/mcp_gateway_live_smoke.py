#!/usr/bin/env python3
"""Live smoke test for the deployed FMStar MCP Gateway (read-only discovery)."""
import json
import os
import sys
import time
import urllib.error
import urllib.request

BASE = os.getenv("MCP_GATEWAY_URL", "https://fmstar-mcp-gateway.onrender.com").rstrip("/")
REQUIRED = ("context7", "microsoft-learn", "cloudflare-docs", "deepwiki")
OPTIONAL = ("21st", "google-developer-knowledge", "omniroute")


def request(payload, timeout=20):
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        BASE + "/mcp", data=body,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        raw = response.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise RuntimeError("gateway response exceeded 1 MiB")
        return json.loads(raw.decode("utf-8")) if raw else None


def main():
    deadline = time.monotonic() + 210
    while True:
        try:
            with urllib.request.urlopen(BASE + "/health", timeout=8) as response:
                if response.status == 200:
                    break
        except Exception:
            if time.monotonic() >= deadline:
                raise SystemExit("FAIL gateway did not become healthy within 210 seconds")
            time.sleep(5)

    init = request({
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                   "clientInfo": {"name": "FMStar-live-smoke", "version": "1"}},
    })
    assert init.get("result", {}).get("serverInfo", {}).get("name") == "FMStar MCP Gateway"
    listed = request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    tools = listed.get("result", {}).get("tools", [])
    names = {item.get("name") for item in tools}
    assert {"list_upstream_servers", "discover_upstream_tools",
            "call_readonly_documentation_tool"}.issubset(names)
    print("PASS gateway initialize + tools/list")

    failures = []
    for upstream in REQUIRED + OPTIONAL:
        try:
            result = request({
                "jsonrpc": "2.0", "id": 10 + len(failures),
                "method": "tools/call",
                "params": {"name": "discover_upstream_tools",
                           "arguments": {"upstream": upstream}},
            })
            rpc_result = result.get("result", {})
            payload = rpc_result.get("structuredContent", {})
            if not payload.get("connected"):
                detail = (rpc_result.get("content") or [{}])[0].get("text", "upstream did not report connected")
                raise RuntimeError(detail[:240])
            print(f"PASS {upstream}: {payload.get('tool_count', 0)} tools")
            if upstream == "context7":
                tool = next(item for item in payload.get("tools", []) if item.get("name") == "resolve-library-id")
                schema = tool.get("inputSchema", {})
                properties = schema.get("properties", {})
                required = schema.get("required", [])
                args = {}
                for key in required:
                    low = key.lower()
                    if low in ("libraryname", "library_name", "name"):
                        args[key] = "Next.js"
                    elif low in ("query", "description"):
                        args[key] = "Find official Next.js routing documentation"
                    elif properties.get(key, {}).get("type") == "string":
                        args[key] = "Next.js"
                call = request({
                    "jsonrpc": "2.0", "id": 40, "method": "tools/call",
                    "params": {"name": "call_readonly_documentation_tool",
                               "arguments": {"upstream": "context7",
                                             "tool_name": "resolve-library-id",
                                             "arguments": args}},
                })
                called = call.get("result", {})
                if called.get("isError"):
                    raise RuntimeError("Context7 read-only tool invocation failed: " +
                                       str((called.get("content") or [{}])[0].get("text", ""))[:240])
                print("PASS context7 resolve-library-id executed through gateway")
        except Exception as exc:
            failures.append((upstream, str(exc)[:180]))
            level = "FAIL" if upstream in REQUIRED else "WARN"
            print(f"{level} {upstream}: {type(exc).__name__}: {exc}")

    required_failed = [name for name, _ in failures if name in REQUIRED]
    print(f"Gateway live discovery: {len(REQUIRED + OPTIONAL) - len(failures)}/{len(REQUIRED + OPTIONAL)} upstreams connected.")
    return 1 if required_failed else 0


if __name__ == "__main__":
    sys.exit(main())
