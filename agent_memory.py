"""FMStar Unified Agent Memory & claude-mem Store.

Manages persistent observations in memory/claude_mem_store.json and
markdown decision logs in .claude/memory/conversation-log.md.
"""

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Dict, List


MEMORY_FILES: Dict[str, str] = {
    "conversation_log": ".claude/memory/conversation-log.md",
    "claude_mem_store": "memory/claude_mem_store.json",
    "state_json": "memory/state.json",
    "unified_memory": "memory/FMSTAR_UNIFIED_MEMORY.md",
    "project_memory": ".claude/skills/unlazy-safe/memory/project-memory.md",
}


def load_memory() -> Dict[str, object]:
    """Check and load availability of FMStar memory files."""
    files_loaded: List[str] = []
    for key, rel_path in MEMORY_FILES.items():
        if Path(rel_path).exists():
            files_loaded.append(key)
    return {
        "memory_ready": len(files_loaded) > 0,
        "files_loaded": files_loaded,
    }


def _read_mem_store() -> List[Dict[str, str]]:
    store_path = Path(MEMORY_FILES["claude_mem_store"])
    if not store_path.exists():
        return []
    try:
        data = json.loads(store_path.read_text(encoding="utf-8", errors="ignore"))
        obs = data.get("observations", []) if isinstance(data, dict) else []
        return [item for item in obs if isinstance(item, dict)]
    except Exception:
        return []


def _write_mem_store(observations: List[Dict[str, str]]) -> None:
    store_path = Path(MEMORY_FILES["claude_mem_store"])
    store_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"observations": observations}
    store_path.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )


def record_mem_observation(kind: str, detail: str, actor: str = "FMStar") -> Dict[str, object]:
    """Record a clean observation entry attributed to any contributor (actor)."""
    clean_kind = " ".join((kind or "note").split()).strip()[:40]
    clean_actor = " ".join((actor or "FMStar").split()).strip()[:40] or "FMStar"
    clean_detail = " ".join((detail or "").split()).strip()
    if not clean_detail:
        return {"recorded": False, "reason": "empty detail"}

    obs = _read_mem_store()
    entry = {
        "actor": clean_actor,
        "kind": clean_kind,
        "detail": clean_detail[:280],
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    obs.append(entry)
    obs = obs[-100:]
    _write_mem_store(obs)

    log_path = Path(MEMORY_FILES["conversation_log"])
    log_path.parent.mkdir(parents=True, exist_ok=True)
    if not log_path.exists():
        log_path.write_text("# سجل القرارات والمحادثات المنجزة — FMStar-\n", encoding="utf-8")
    existing = log_path.read_text(encoding="utf-8", errors="ignore").rstrip("\n")
    formatted_line = f"- [{clean_actor}/{clean_kind}] {clean_detail[:280]}"
    log_path.write_text(existing + "\n" + formatted_line + "\n", encoding="utf-8")

    return {"recorded": True, "entry": entry, "total_observations": len(obs)}


def recall_claude_mem(limit: int = 10) -> Dict[str, object]:
    """Recall recent observations from memory/claude_mem_store.json."""
    obs = _read_mem_store()
    recent = obs[-limit:] if limit > 0 else obs
    formatted = [
        f"[{x.get('actor', 'FMStar')}/{x.get('kind', 'note')}] {x.get('detail', '')}"
        for x in recent
    ]
    return {
        "recalled": True,
        "count": len(obs),
        "recent_observations": recent,
        "formatted": formatted,
    }


def compact_memory_log(max_entries: int = 25) -> Dict[str, object]:
    """Deduplicate and compact conversation-log.md while keeping latest entries."""
    log_path = Path(MEMORY_FILES["conversation_log"])
    if not log_path.exists():
        return {"compacted": False, "reason": "conversation_log missing"}

    lines = log_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    header = [ln for ln in lines if ln.startswith("#")]
    items = [ln.strip() for ln in lines if ln.strip().startswith("-")]

    seen = set()
    unique_items: List[str] = []
    for item in items:
        norm = " ".join(item.split()).lower()
        if norm not in seen:
            seen.add(norm)
            unique_items.append(item)

    kept = unique_items[-max_entries:] if max_entries > 0 else unique_items
    title = header[0] if header else "# سجل القرارات والمحادثات المنجزة — FMStar-"
    out_lines = [title] + kept
    log_path.write_text("\n".join(out_lines) + "\n", encoding="utf-8")

    return {
        "compacted": True,
        "before_entries": len(items),
        "after_entries": len(kept),
        "removed_duplicates": max(0, len(items) - len(unique_items)),
    }


def compress_claude_mem(max_observations: int = 25) -> Dict[str, object]:
    """Deduplicate and compact memory/claude_mem_store.json observations."""
    obs = _read_mem_store()
    before = len(obs)
    seen = set()
    unique_obs: List[Dict[str, str]] = []
    for item in obs:
        key = (
            " ".join(str(item.get("actor", "FMStar")).split()).lower(),
            " ".join(str(item.get("kind", "note")).split()).lower(),
            " ".join(str(item.get("detail", "")).split()).lower(),
        )
        if key not in seen:
            seen.add(key)
            unique_obs.append(item)

    kept = unique_obs[-max_observations:] if max_observations > 0 else unique_obs
    _write_mem_store(kept)
    return {
        "compressed": True,
        "before_observations": before,
        "after_observations": len(kept),
        "removed_duplicates": max(0, before - len(unique_obs)),
    }


def record_claude_mem_observation(
    category: str,
    content: str,
    actor: str = "FMStar",
    tags: List[str] | None = None,
) -> Dict[str, object]:
    """Compatibility wrapper for CLI-Anything bridge observations."""
    tag_prefix = f"[{'/'.join(tags)}] " if tags else ""
    return record_mem_observation(
        kind=category,
        detail=f"{tag_prefix}{content}",
        actor=actor,
    )


if __name__ == "__main__":
    mem = load_memory()
    print("memory_ready:", mem["memory_ready"], "| files_loaded:", mem["files_loaded"])
    print("compact:", compact_memory_log())
