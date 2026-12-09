"""Song-generation adapter.

No provider is wired in this module yet. Returning None is intentional: a
placeholder ID3 header is not an audio file and must never be advertised as
a successful generation.
"""
from typing import Optional


def generate_song_music(text: str) -> Optional[str]:
    if not isinstance(text, str) or not text.strip():
        return None
    # A real music provider adapter must be configured before this returns a file.
    return None
