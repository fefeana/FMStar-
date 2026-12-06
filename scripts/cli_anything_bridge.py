#!/usr/bin/env python3
"""
FMStar CLI-Anything Auto Memory Bridge.
Writes unified cloud/local state to memory/state.json and memory/FMSTAR_UNIFIED_MEMORY.md.
"""

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path


def sync_memory(note: str = "", commit: str = "") -> dict:
    resolved_note = (note or os.environ.get("RUN_NOTE") or "Auto sync").strip()
    resolved_commit = (commit or os.environ.get("COMMIT_SHA") or "local").strip()
    updated_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    out_dir = Path("memory")
    out_dir.mkdir(parents=True, exist_ok=True)

    providers = {
        "supabase": bool((os.environ.get("SUPABASE_URL") or "").strip() and (os.environ.get("SUPABASE_ANON_KEY") or os.environ.get("SUPABASE_KEY") or "").strip()),
        "firebase": bool((os.environ.get("FIREBASE_DB_URL") or "").strip()),
        "gemini": bool((os.environ.get("GEMINI_API_KEY") or "").strip()),
        "claude": bool((os.environ.get("CLAUDE_API_KEY") or os.environ.get("ANTHROPIC_API_KEY") or "").strip()),
        "chatgpt": bool((os.environ.get("OPENAI_API_KEY") or "").strip()),
        "omniroute": bool((os.environ.get("OMNIROUTE_BASE_URL") or "").strip()),
    }

    state = {
        "updated_at": updated_at,
        "commit": resolved_commit,
        "note": resolved_note,
        "providers": providers,
    }
    (out_dir / "state.json").write_text(
        json.dumps(state, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )

    targets_summary = ", ".join([
        "GitHub Actions",
        f"Supabase ({'enabled' if providers['supabase'] else 'standby'})",
        f"Firebase ({'enabled' if providers['firebase'] else 'standby'})",
        f"Google AI Studio ({'configured' if providers['gemini'] else 'standby'})",
        f"Claude ({'configured' if providers['claude'] else 'standby'})",
        f"ChatGPT ({'configured' if providers['chatgpt'] else 'standby'})",
        f"OmniRoute ({'configured' if providers['omniroute'] else 'standby'})",
    ])
    md_content = (
        "# FMStar Unified Cloud Memory (Auto)\n"
        f"- **Last Sync (UTC):** {updated_at}\n"
        f"- **Commit:** `{resolved_commit}`\n"
        f"- **Note:** {resolved_note}\n"
        f"- **Connected Cloud Targets:** {targets_summary}\n"
    )
    (out_dir / "FMSTAR_UNIFIED_MEMORY.md").write_text(md_content, encoding="utf-8")
    print("✅ CLI-Anything bridge updated memory/state.json and memory/FMSTAR_UNIFIED_MEMORY.md")
    return state


def build_command_payload(task: str, target: str = "FMStar-", args: list[str] | None = None) -> dict:
    return {
        "repo": os.environ.get("FMSTAR_REPO", target),
        "task": (task or "status").strip(),
        "args": args or [],
        "pqc_algorithms": {
            "kem": os.environ.get("FMSTAR_ML_KEM_ALG", "ML-KEM-768"),
            "dsa": os.environ.get("FMSTAR_ML_DSA_ALG", "ML-DSA-65"),
            "slh_dsa": os.environ.get("FMSTAR_SLH_DSA_ALG", "SLH-DSA-SHA2-128s"),
        },
    }


def main():
    parser = argparse.ArgumentParser(description="FMStar CLI-Anything Auto Memory Bridge")
    parser.add_argument("task", nargs="?", default="", help="Optional task name for payload output")
    parser.add_argument("extra_args", nargs="*", help="Optional task arguments")
    parser.add_argument("--note", default="", help="Sync note for memory update")
    parser.add_argument("--commit", default="", help="Git commit SHA")
    args = parser.parse_args()
    if args.task and not args.note and not args.commit:
        payload = build_command_payload(args.task, args=args.extra_args)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    sync_memory(note=args.note, commit=args.commit)


if __name__ == "__main__":
    main()
