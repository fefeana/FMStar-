#!/usr/bin/env python3
"""Assemble the public, static FMStar website for GitHub Pages.

Only browser-facing files are copied. Python/server code, credentials/configuration,
Android sources, development tooling, and repository metadata are never published.
"""
from pathlib import Path
import subprocess
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "_site"

PUBLIC_EXTENSIONS = {
    ".html", ".htm", ".css", ".js", ".mjs", ".webp", ".png", ".jpg",
    ".jpeg", ".gif", ".svg", ".ico", ".mp3", ".wav", ".ogg", ".mp4",
    ".webm", ".woff", ".woff2", ".ttf", ".otf", ".webmanifest",
}
EXCLUDED_PARTS = {
    ".git", ".github", ".claude", ".agents", "node_modules", ".venv",
    "venv", "__pycache__", "app", "tests", "_archive_old_versions",
    "backend", "ai-brain", "ai -brain", "media-engine", "services",
    "infrastructure", "gradle", "memory", "docs", "skills", "scripts",
    "frontend", "supabase", "core", "Agents", "agents", "claude-agent",
    "claude-agent-server", "build", "dist",
}
EXCLUDED_NAMES = {
    "mcp.json", "metadata.json", "package.json", "package-lock.json",
    "yarn.lock", "pnpm-lock.yaml",
}

def tracked_files():
    result = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, check=True,
        stdout=subprocess.PIPE,
    )
    return [Path(p.decode("utf-8")) for p in result.stdout.split(b"\0") if p]

def is_public(path: Path) -> bool:
    if path.name in EXCLUDED_NAMES or path.suffix.lower() not in PUBLIC_EXTENSIONS:
        return False
    if path.name.startswith(".") or any(part in EXCLUDED_PARTS for part in path.parts):
        return False
    if any(part.startswith(".") for part in path.parts):
        return False
    return True

def main():
    if OUTPUT.exists():
        shutil.rmtree(OUTPUT)
    OUTPUT.mkdir(parents=True)

    copied = []
    for relative in tracked_files():
        if not is_public(relative):
            continue
        source = ROOT / relative
        if not source.is_file():
            continue
        destination = OUTPUT / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
        copied.append(relative.as_posix())

    if not (OUTPUT / "index.html").is_file():
        print("ERROR: root index.html is missing; refusing to publish.", file=sys.stderr)
        return 1

    # Disable Jekyll processing so static assets and underscore paths are preserved.
    (OUTPUT / ".nojekyll").write_text("", encoding="utf-8")

    forbidden = {".py", ".env", ".yml", ".yaml", ".toml", ".go", ".gradle", ".kts"}
    leaked = [p for p in OUTPUT.rglob("*") if p.is_file() and p.suffix.lower() in forbidden]
    if leaked:
        print("ERROR: non-public files found in Pages output: " + ", ".join(map(str, leaked)), file=sys.stderr)
        return 1

    print(f"GitHub Pages staging complete: {len(copied)} public files copied.")
    for name in copied:
        print(f"  - {name}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
