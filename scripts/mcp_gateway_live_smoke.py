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
OPTIONAL = ("21st", "google-developer-knowledge")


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
            payload = result.get("result", {}).get("structuredContent", {})
            if not payload.get("connected"):
                raise RuntimeError("upstream did not report connected")
            print(f"PASS {upstream}: {payload.get('tool_count', 0)} tools")
        except Exception as exc:
            failures.append((upstream, str(exc)[:180]))
            level = "FAIL" if upstream in REQUIRED else "WARN"
            print(f"{level} {upstream}: {type(exc).__name__}: {exc}")

    required_failed = [name for name, _ in failures if name in REQUIRED]
    print(f"Gateway live discovery: {len(REQUIRED + OPTIONAL) - len(failures)}/6 upstreams connected.")
    return 1 if required_failed else 0


if __name__ == "__main__":
    sys.exit(main())
