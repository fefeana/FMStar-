# FMStar Safe Archive

This directory stores superseded project variants without discarding their contents.

## Archived in this change

- `backend-main-fastapi-prototype.py`: the former standalone FastAPI prototype. Production runs the canonical root `server_3000.py` through Render, Docker, and Procfile.
- `public-index-legacy.html`: the former secondary public index. The canonical studio entry point is the repository-root `index.html`.

The archived files are preserved byte-for-byte from the source branch. Other alternate pages and service folders remain in their original locations until their runtime references are audited; no speculative bulk moves are made.

Do not restore an archived file as an entry point without reviewing `docs/ARCHITECTURE.md`.
