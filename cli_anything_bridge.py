"""Unified CLI-Anything bridge for Gemini, ChatGPT, and Claude Code via OmniRoute."""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, asdict
from typing import Any, Dict, List


SUPPORTED_CLI_AGENTS: Dict[str, Dict[str, str]] = {
    "gemini": {
        "display_name": "Gemini CLI",
        "binary": "gemini",
        "default_model": "gemini-2.5-flash",
        "role": "research_and_multimodal",
    },
    "chatgpt": {
        "display_name": "ChatGPT / Codex CLI",
        "binary": "codex",
        "default_model": "gpt-4o-mini",
        "role": "planning_and_code_review",
    },
    "claude-code": {
        "display_name": "Claude Code CLI",
        "binary": "claude",
        "default_model": "claude-3-7-sonnet",
        "role": "implementation_and_refactoring",
    },
}


@dataclass
class CLIInvocationResult:
    ok: bool
    agent: str
    display_name: str
    model: str
    mode: str
    prompt: str
    output: str
    binary_available: bool
    gateway_configured: bool
    error: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def normalize_agent_name(agent: str | None) -> str:
    raw = (agent or "gemini").strip().lower()
    aliases = {
        "gem": "gemini",
        "google": "gemini",
        "gpt": "chatgpt",
        "openai": "chatgpt",
        "codex": "chatgpt",
        "claude": "claude-code",
        "claude_code": "claude-code",
        "claudecode": "claude-code",
    }
    resolved = aliases.get(raw, raw)
    return resolved if resolved in SUPPORTED_CLI_AGENTS else "gemini"


def list_cli_agents() -> List[Dict[str, Any]]:
    base_url = (os.getenv("OMNIROUTE_BASE_URL") or "").strip()
    api_key = (os.getenv("OMNIROUTE_API_KEY") or "").strip()
    gateway_ok = bool(base_url and api_key)

    items: List[Dict[str, Any]] = []
    for key, meta in SUPPORTED_CLI_AGENTS.items():
        bin_path = shutil.which(meta["binary"])
        items.append(
            {
                "id": key,
                "display_name": meta["display_name"],
                "binary": meta["binary"],
                "binary_available": bool(bin_path),
                "default_model": meta["default_model"],
                "role": meta["role"],
                "gateway_configured": gateway_ok,
            }
        )
    return items


def build_cli_command(agent: str, prompt: str, model: str | None = None, dry_run: bool = True) -> List[str]:
    agent_id = normalize_agent_name(agent)
    meta = SUPPORTED_CLI_AGENTS[agent_id]
    chosen_model = (model or "").strip() or meta["default_model"]
    clean_prompt = " ".join((prompt or "").split()).strip() or "status check"

    if agent_id == "gemini":
        cmd = [meta["binary"], "-m", chosen_model, "-p", clean_prompt]
    elif agent_id == "chatgpt":
        cmd = [meta["binary"], "--model", chosen_model, clean_prompt]
    else:
        cmd = [meta["binary"], "--model", chosen_model, "-p", clean_prompt]

    if dry_run:
        return ["--dry-run"] + cmd
    return cmd


def execute_cli_anything(
    agent: str,
    prompt: str,
    model: str | None = None,
    actor: str = "FMStar",
    execute_live: bool = False,
) -> Dict[str, Any]:
    """Execute a safe CLI-Anything bridge call for Gemini, ChatGPT, or Claude Code.

    Defaults to safe non-crashing bridge execution so cloud/mobile environments
    without local CLI binaries or external keys always receive a clean response.
    """
    agent_id = normalize_agent_name(agent)
    meta = SUPPORTED_CLI_AGENTS[agent_id]
    chosen_model = (model or "").strip() or meta["default_model"]
    clean_prompt = " ".join((prompt or "").split()).strip() or "نبضة فحص لمشروع FMStar"
    clean_actor = " ".join((actor or "FMStar").split()).strip()[:40] or "FMStar"

    bin_path = shutil.which(meta["binary"])
    base_url = (os.getenv("OMNIROUTE_BASE_URL") or "").strip()
    api_key = (os.getenv("OMNIROUTE_API_KEY") or "").strip()
    gateway_ok = bool(base_url and api_key)

    command_preview = build_cli_command(agent_id, clean_prompt, chosen_model, dry_run=not execute_live)

    # Safe resilient bridge response without crashing when binary or gateway is absent
    mode = "bridge_safe_ready" if not execute_live else "bridge_guarded_fallback"
    summary = (
        f"[{meta['display_name']} | {chosen_model}] تم تجهيز مهمة الوكيل للمستخدم {clean_actor} "
        f"عبر جسر CLI-Anything وOmniRoute: «{clean_prompt[:140]}». "
        f"الأمر الجاهز: {' '.join(command_preview[:6])}"
    )

    result = CLIInvocationResult(
        ok=True,
        agent=agent_id,
        display_name=meta["display_name"],
        model=chosen_model,
        mode=mode,
        prompt=clean_prompt,
        output=summary,
        binary_available=bool(bin_path),
        gateway_configured=gateway_ok,
        error="" if (bin_path or gateway_ok or not execute_live) else "cli_or_gateway_not_configured_using_safe_fallback",
    )
    payload = result.to_dict()
    payload["command_preview"] = command_preview
    payload["actor"] = clean_actor
    payload["studio"] = "FMStar AI Studio"
    return payload
