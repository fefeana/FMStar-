#!/usr/bin/env python3
"""Live smoke test for the deployed FMStar backend and its OmniRoute bridge."""

import json
import os
import sys
import urllib.error
import urllib.request


def request_json(url, payload=None, timeout=20):
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {
        "Accept": "application/json",
        "Origin": os.environ.get("FMSTAR_TEST_ORIGIN", "https://fefeana.github.io"),
        "User-Agent": "FMStar-Live-Smoke-Test/1.0",
    }
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as response:
        raw = response.read().decode("utf-8", errors="replace")
        try:
            return response.status, json.loads(raw)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Expected JSON from {url}; received: {raw[:300]}") from exc


def main():
    base_url = os.environ.get("FMSTAR_LIVE_URL", "https://fmstar-ai-studio.onrender.com").strip().rstrip("/")
    if not base_url:
        print("FMSTAR_LIVE_URL is empty.", file=sys.stderr)
        return 2

    try:
        health_status, health = request_json(f"{base_url}/api/v1/bridge/status", timeout=15)
        print(f"Health HTTP {health_status}: {json.dumps(health, ensure_ascii=False)[:500]}")
        if health_status != 200 or health.get("status") != "ok":
            print("Backend health check failed.", file=sys.stderr)
            return 1

        status, result = request_json(
            f"{base_url}/api/v1/bridge/run",
            {"prompt": "اختبار اتصال OmniRoute من استوديو FMStar", "agent": "auto", "mode": "smoke-test"},
            timeout=35,
        )
        print(f"Bridge HTTP {status}: {json.dumps(result, ensure_ascii=False)[:700]}")
        if status != 200 or not result.get("ok"):
            print("Bridge request failed.", file=sys.stderr)
            return 1
        if result.get("provider") != "omniroute" or result.get("degraded"):
            print(
                "Backend is reachable, but OmniRoute did not answer this test. "
                "Check OMNIROUTE_BASE_URL and OMNIROUTE_API_KEY in the hosting environment.",
                file=sys.stderr,
            )
            return 1
        print("OmniRoute connection verified.")
        return 0
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        print(f"HTTP {exc.code}: {detail}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Live check failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
