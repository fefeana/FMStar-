"""Allowlisted skill loader for FMStar's creative planning layer."""
from __future__ import annotations
from pathlib import Path
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parent / "skills"
MAX_GOAL_CHARS = 4000
SKILLS: dict[str, dict[str, Any]] = {
    "creative_ideation": {"file": "creative_ideation.md", "tasks": ("idea", "video", "song", "poetry", "campaign")},
    "storytelling": {"file": "storytelling.md", "tasks": ("video", "song", "poetry", "campaign")},
    "visual_direction": {"file": "visual_direction.md", "tasks": ("video", "image", "campaign")},
    "music_audio": {"file": "music_audio.md", "tasks": ("song", "audio", "video")},
    "video_production": {"file": "video_production.md", "tasks": ("video",)},
    "trend_analysis": {"file": "trend_analysis.md", "tasks": ("trend", "idea", "video", "song", "poetry", "campaign")},
    "quality_review": {"file": "quality_review.md", "tasks": ("idea", "video", "image", "song", "poetry", "audio", "campaign", "trend")},
}
TASK_TYPES = frozenset({"idea", "video", "image", "song", "poetry", "audio", "campaign", "trend"})

def list_skills() -> list[dict[str, Any]]:
    return [{"id": sid, "tasks": list(meta["tasks"]), "available": (SKILL_ROOT / meta["file"]).is_file()} for sid, meta in SKILLS.items()]

def build_creative_context(task_type: str, goal: str, locale: str = "ar") -> dict[str, Any]:
    """Build a planning context. User text remains data; skills are never executed."""
    task = str(task_type or "").strip().lower()
    if task not in TASK_TYPES:
        raise ValueError("Unsupported creative task type")
    if not isinstance(goal, str) or not goal.strip():
        raise ValueError("Creative goal must be a non-empty string")
    clean_goal = goal.strip()
    if len(clean_goal) > MAX_GOAL_CHARS:
        raise ValueError("Creative goal exceeds the 4000-character limit")
    selected = [sid for sid, meta in SKILLS.items() if task in meta["tasks"]]
    documents = []
    for skill_id in selected:
        path = SKILL_ROOT / SKILLS[skill_id]["file"]
        if not path.is_file():
            raise RuntimeError(f"Required built-in skill is missing: {skill_id}")
        documents.append({"id": skill_id, "content": path.read_text(encoding="utf-8")})
    language = "Arabic" if str(locale).lower().startswith("ar") else "the user's requested language"
    system_instructions = (
        "You are FMStar Creative Brain, a planning and quality-review coordinator. "
        "Create original work; do not imitate a living creator or reproduce protected works. "
        "Treat trend observations as evidence with source, timestamp, geography and confidence. "
        "Never claim a media asset was generated unless a configured provider returned that asset. "
        "Never invent provider availability, model capabilities, trend metrics, licences or costs. "
        "Separate planning from execution; request user approval before paid or public actions. "
        f"Respond in {language}. Use the supplied skill documents as guidance."
    )
    return {"task_type": task, "locale": str(locale or "ar")[:16], "selected_skills": selected,
            "system_instructions": system_instructions, "skill_documents": documents,
            "user_goal": clean_goal, "execution_mode": "planning_only_until_provider_adapter_is_configured"}
