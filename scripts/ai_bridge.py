#!/usr/bin/env python3
"""
FMStar CLI-Anything & Multi-Agent Bridge (Claude + Gemini + ChatGPT + OmniRoute)
Zero-dependency, crash-proof bridge usable both as a CLI tool and imported by server_3000.py.
"""

import argparse
import json
import os
import py_compile
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_OMNIROUTE_LOCAL = (os.getenv("OMNIROOT_LOCAL_URL") or os.getenv("OMNIROUTE_LOCAL_URL") or "").strip()

AGENT_MODELS = {
    "auto": (os.getenv("OMNIROOT_MODEL") or os.getenv("OMNIROUTE_MODEL") or "gemini-2.5-flash"),
    "gemini": os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
    "claude": os.getenv("CLAUDE_MODEL", "claude-3-7-sonnet-latest"),
    "chatgpt": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
}


def check_tools():
    tools = {}
    for cmd in ["claude", "gemini", "codex", "cli-anything", "cli-anything-hub"]:
        tools[cmd] = shutil.which(cmd)
    return tools


def _build_omniroute_candidates(base_url: str):
    cleaned = (base_url or "").strip().rstrip(" \t\r\n.,;").rstrip("/")
    if not cleaned:
        return []
    if cleaned.endswith("/chat/completions") or "/chat/completions" in cleaned or cleaned.endswith("/responses"):
        return [cleaned]
    candidates = []
    if cleaned.endswith("/v1") or cleaned.endswith("/api/v1"):
        candidates.append(f"{cleaned}/chat/completions")
        root_part = cleaned.rsplit("/v1", 1)[0]
        if root_part:
            candidates.append(f"{root_part}/v1/chat/completions")
    else:
        candidates.append(f"{cleaned}/v1/chat/completions")
        candidates.append(f"{cleaned}/chat/completions")
    seen = []
    for item in candidates:
        if item not in seen:
            seen.append(item)
    return seen


def _extract_text_from_openai_json(raw: dict) -> str:
    choices = raw.get("choices") or []
    if choices and isinstance(choices[0], dict):
        msg = choices[0].get("message") or {}
        text = msg.get("content") or choices[0].get("text") or ""
        if text:
            return str(text).strip()
    for key in ("output", "optimized_prompt", "text", "preview", "reply", "result"):
        if raw.get(key):
            return str(raw[key]).strip()
    return ""


def _try_cli_agent(prompt_text: str, agent: str = "auto", system_text: str = "", timeout: int = 20):
    tools = check_tools()
    order = ["cli-anything", "claude", "gemini", "codex"] if agent == "auto" else {
        "claude": ["cli-anything", "claude"],
        "gemini": ["cli-anything", "gemini"],
        "chatgpt": ["cli-anything", "codex"],
    }.get(agent, ["cli-anything", "claude", "gemini", "codex"])

    full_prompt = f"{system_text}\n\n{prompt_text}".strip() if system_text else prompt_text
    attempts = []

    for tool_name in order:
        exe = tools.get(tool_name)
        if not exe:
            continue
        if tool_name == "cli-anything":
            cmd = [exe, "run", "--agent", agent, "--json", full_prompt]
        elif tool_name == "claude":
            cmd = [exe, "-p", full_prompt, "--output-format", "json"]
        elif tool_name == "gemini":
            cmd = [exe, "-p", full_prompt]
        else:
            cmd = [exe, "exec", full_prompt]

        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, shell=False)
            out = (proc.stdout or "").strip()
            if proc.returncode == 0 and out:
                parsed_text = out
                try:
                    maybe_json = json.loads(out)
                    if isinstance(maybe_json, dict):
                        parsed_text = (
                            maybe_json.get("result")
                            or maybe_json.get("content")
                            or maybe_json.get("output")
                            or maybe_json.get("preview")
                            or out
                        )
                except Exception:
                    pass
                return {
                    "ok": True,
                    "provider": f"cli:{tool_name}",
                    "agent": agent,
                    "model": tool_name,
                    "preview": str(parsed_text).strip(),
                }, attempts
            attempts.append(f"{tool_name}: exit={proc.returncode}")
        except Exception as exc:
            attempts.append(f"{tool_name}: {exc}")

    return None, attempts


def _try_omniroute(prompt_text: str, agent: str = "auto", system_text: str = "", timeout: int = 25):
    env_url = (os.getenv("OMNIROOT_BASE_URL") or os.getenv("OMNIROUTE_BASE_URL") or os.getenv("OMNIROUTE_CLOUD_URL") or "").strip().rstrip(" \t\r\n.,;").rstrip("/")
    omni_key = (os.getenv("OMNIROOT_API_KEY") or os.getenv("OMNIROUTE_API_KEY") or "").strip()
    model_name = (os.getenv("OMNIROOT_MODEL") or os.getenv("OMNIROUTE_MODEL") or AGENT_MODELS.get(agent, "gemini-2.5-flash")).strip()

    urls_to_try = []
    if env_url and (omni_key or env_url == DEFAULT_OMNIROUTE_LOCAL):
        urls_to_try.append((env_url, omni_key or "cli-anything-local", "omniroute" if omni_key else "omniroute-local"))
    if DEFAULT_OMNIROUTE_LOCAL and DEFAULT_OMNIROUTE_LOCAL != env_url:
        urls_to_try.append((DEFAULT_OMNIROUTE_LOCAL, omni_key or "cli-anything-local", "omniroute-local"))

    attempts = []
    payload = json.dumps({
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_text or "You are FMStar AI Studio creative assistant."},
            {"role": "user", "content": prompt_text},
        ],
    }).encode("utf-8")

    for base_url, auth_key, provider_label in urls_to_try:
        candidates = _build_omniroute_candidates(base_url)
        for idx, endpoint in enumerate(candidates):
            req_timeout = 2 if provider_label == "omniroute-local" else timeout
            req = urllib.request.Request(
                endpoint,
                data=payload,
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "User-Agent": "FMStar-Studio-CLI-Anything/2.0",
                    "Authorization": f"Bearer {auth_key}",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=req_timeout) as resp:
                    raw = json.loads(resp.read().decode("utf-8", errors="ignore"))
                    text = _extract_text_from_openai_json(raw)
                    if text:
                        return {
                            "ok": True,
                            "provider": provider_label,
                            "agent": agent,
                            "model": raw.get("model", model_name),
                            "preview": text,
                        }, attempts
                    attempts.append(f"{provider_label}: empty content")
                    break
            except urllib.error.HTTPError as he:
                parsed_ep = urllib.parse.urlparse(endpoint)
                safe_ep = f"{parsed_ep.scheme}://{parsed_ep.netloc}{parsed_ep.path}"
                attempts.append(f"{provider_label} ({safe_ep}): HTTP {he.code}")
                if he.code == 404 and idx < len(candidates) - 1:
                    continue
                break
            except Exception as exc:
                attempts.append(f"{provider_label}: {exc}")
                break

    return None, attempts


def _try_direct_env_apis(prompt_text: str, agent: str = "auto", system_text: str = "", timeout: int = 25):
    attempts = []
    gemini_key = (os.getenv("GEMINI_API_KEY") or os.getenv("GEMINI_KEY-KEY") or "").strip()
    openai_key = (os.getenv("OPENAI_API_KEY") or "").strip()
    anthropic_key = (os.getenv("ANTHROPIC_API_KEY") or "").strip()

    order = []
    if agent == "claude":
        order = ["claude", "gemini", "chatgpt"]
    elif agent == "chatgpt":
        order = ["chatgpt", "gemini", "claude"]
    else:
        order = ["gemini", "chatgpt", "claude"]

    sys_msg = system_text or "You are FMStar AI Studio creative assistant."

    for target in order:
        if target == "gemini" and gemini_key:
            endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={urllib.parse.quote(gemini_key)}"
            g_payload = json.dumps({"contents": [{"parts": [{"text": f"{sys_msg}\n\n{prompt_text}"}]}]}).encode("utf-8")
            req = urllib.request.Request(endpoint, data=g_payload, headers={"Content-Type": "application/json"}, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    raw = json.loads(resp.read().decode("utf-8", errors="ignore"))
                    cands = raw.get("candidates") or []
                    if cands:
                        parts = (cands[0].get("content") or {}).get("parts") or []
                        if parts and parts[0].get("text"):
                            return {
                                "ok": True,
                                "provider": "gemini-direct",
                                "agent": "gemini",
                                "model": "gemini-2.5-flash",
                                "preview": parts[0]["text"].strip(),
                            }, attempts
            except Exception as exc:
                attempts.append(f"gemini-direct: {exc}")

        elif target == "chatgpt" and openai_key:
            o_payload = json.dumps({
                "model": AGENT_MODELS["chatgpt"],
                "messages": [{"role": "system", "content": sys_msg}, {"role": "user", "content": prompt_text}],
            }).encode("utf-8")
            req = urllib.request.Request(
                "https://api.openai.com/v1/chat/completions",
                data=o_payload,
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {openai_key}"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    raw = json.loads(resp.read().decode("utf-8", errors="ignore"))
                    text = _extract_text_from_openai_json(raw)
                    if text:
                        return {
                            "ok": True,
                            "provider": "openai-direct",
                            "agent": "chatgpt",
                            "model": raw.get("model", AGENT_MODELS["chatgpt"]),
                            "preview": text,
                        }, attempts
            except Exception as exc:
                attempts.append(f"openai-direct: {exc}")

        elif target == "claude" and anthropic_key:
            a_payload = json.dumps({
                "model": AGENT_MODELS["claude"],
                "max_tokens": 1024,
                "system": sys_msg,
                "messages": [{"role": "user", "content": prompt_text}],
            }).encode("utf-8")
            req = urllib.request.Request(
                "https://api.anthropic.com/v1/messages",
                data=a_payload,
                headers={
                    "Content-Type": "application/json",
                    "x-api-key": anthropic_key,
                    "anthropic-version": "2023-06-01",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    raw = json.loads(resp.read().decode("utf-8", errors="ignore"))
                    content_list = raw.get("content") or []
                    if content_list and isinstance(content_list[0], dict) and content_list[0].get("text"):
                        return {
                            "ok": True,
                            "provider": "claude-direct",
                            "agent": "claude",
                            "model": raw.get("model", AGENT_MODELS["claude"]),
                            "preview": content_list[0]["text"].strip(),
                        }, attempts
            except Exception as exc:
                attempts.append(f"claude-direct: {exc}")

    return None, attempts


def run_bridge(
    prompt_text: str,
    agent: str = "auto",
    mode: str = "studio",
    system_text: str = "You are FMStar AI Studio creative assistant.",
):
    clean_prompt = (prompt_text or "").strip()
    if not clean_prompt:
        return {"ok": False, "error": "prompt is required", "provider": "bridge"}

    normalized_agent = (agent or "auto").strip().lower()
    if normalized_agent not in ("auto", "claude", "gemini", "chatgpt"):
        normalized_agent = "auto"

    diagnostics = []

    # OmniRoot is the primary routing gateway when configured; local CLIs are fallback only.
    res, omni_diag = _try_omniroute(clean_prompt, agent=normalized_agent, system_text=system_text)
    diagnostics.extend(omni_diag)
    if res:
        res["diagnostics"] = diagnostics
        return res

    res, cli_diag = _try_cli_agent(clean_prompt, agent=normalized_agent, system_text=system_text)
    diagnostics.extend(cli_diag)
    if res:
        res["diagnostics"] = diagnostics
        return res

    res, api_diag = _try_direct_env_apis(clean_prompt, agent=normalized_agent, system_text=system_text)
    diagnostics.extend(api_diag)
    if res:
        res["diagnostics"] = diagnostics
        return res

    # Resilient zero-crash local synthesis fallback
    preview = (
        f"✨ [معاينة FMStar المرنة | الوضع: {mode} | المسار: {normalized_agent}]:\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"{clean_prompt}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"تم تجهيز المسودة محلياً بنجاح عبر جسر الشفاء الذاتي (CLI-Anything Bridge) لضمان عدم توقف الاستوديو."
    )
    return {
        "ok": True,
        "degraded": True,
        "provider": "studio-local",
        "agent": normalized_agent,
        "model": "cli-anything-resilient-local",
        "preview": preview,
        "note": "للتوليد السحابي المباشر فعّل خادم OmniRoute نشط أو أضف GEMINI_API_KEY / OPENAI_API_KEY / ANTHROPIC_API_KEY أو ثبّت CLI محلياً.",
        "diagnostics": diagnostics,
    }


def audit_project():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    python_targets = [
        "server_3000.py",
        "backend/server_3000.py",
        "scripts/ai_bridge.py",
        "scripts/check_omniroute_live.py",
        "poetry_engine.py",
        "song_engine.py",
        "fmstar_audio_architect.py",
    ]
    syntax_checks = {}
    for rel in python_targets:
        full = os.path.join(root, rel)
        if not os.path.isfile(full):
            syntax_checks[rel] = "missing"
            continue
        try:
            py_compile.compile(full, doraise=True)
            syntax_checks[rel] = "ok"
        except Exception as exc:
            syntax_checks[rel] = f"error: {exc}"

    required_files = ["index.html", "render.yaml", "Dockerfile", "Procfile", "tests/test_fmstar_studio.py"]
    files_status = {rel: os.path.isfile(os.path.join(root, rel)) for rel in required_files}

    return {
        "ok": all(v == "ok" for v in syntax_checks.values()) and all(files_status.values()),
        "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "syntax": syntax_checks,
        "files": files_status,
        "health": health_status(),
    }


def health_status():
    omni_url = (os.getenv("OMNIROOT_BASE_URL") or os.getenv("OMNIROUTE_BASE_URL") or os.getenv("OMNIROUTE_CLOUD_URL") or DEFAULT_OMNIROUTE_LOCAL).strip()
    return {
        "status": "ok",
        "mode": "cli-anything-free-bridge",
        "omniroute_url": omni_url,
        "available_clis": check_tools(),
        "env_providers": {
            "omniroute": bool((os.getenv("OMNIROOT_BASE_URL") or os.getenv("OMNIROUTE_BASE_URL") or os.getenv("OMNIROUTE_CLOUD_URL") or "").strip() and (os.getenv("OMNIROOT_API_KEY") or os.getenv("OMNIROUTE_API_KEY") or "").strip()),
            "omniroot": bool((os.getenv("OMNIROOT_BASE_URL") or "").strip() and (os.getenv("OMNIROOT_API_KEY") or "").strip()),
            "gemini": bool((os.getenv("GEMINI_API_KEY") or os.getenv("GEMINI_KEY-KEY") or "").strip()),
            "chatgpt": bool((os.getenv("OPENAI_API_KEY") or "").strip()),
            "claude": bool((os.getenv("ANTHROPIC_API_KEY") or "").strip()),
        },
        "providers": ["gemini", "chatgpt", "claude"],
    }


def main():
    parser = argparse.ArgumentParser(description="FMStar CLI-Anything Multi-Agent Bridge")
    parser.add_argument("--health", action="store_true", help="Print JSON bridge health status")
    parser.add_argument("--audit", action="store_true", help="Run project syntax and file audit")
    parser.add_argument("--run", dest="prompt", help="Run a prompt across Claude/Gemini/ChatGPT/OmniRoute/Local")
    parser.add_argument("--agent", default="auto", choices=["auto", "claude", "gemini", "chatgpt"], help="Target AI agent")
    parser.add_argument("--mode", default="studio", help="Studio generation mode")
    args = parser.parse_args()

    if args.audit:
        print(json.dumps(audit_project(), indent=2, ensure_ascii=False))
        return
    if args.prompt:
        print(json.dumps(run_bridge(args.prompt, agent=args.agent, mode=args.mode), indent=2, ensure_ascii=False))
        return

    print(json.dumps(health_status(), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
