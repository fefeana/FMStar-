# Backend entry points

The production API/static server is implemented once in the repository-root `server_3000.py`.

- Render starts `python3 server_3000.py`.
- Docker and Procfile also start the same root implementation.
- `backend/server_3000.py` remains a small compatibility wrapper for older launch scripts.
- The former standalone `backend/main.py` FastAPI prototype is preserved in `_archive_old_versions/backend-main-fastapi-prototype.py`; it is not the production API and must not be deployed as a second competing backend.

The canonical server already owns `/api/v1/studio/generate`, `/api/v1/bridge/run`, task status, health, and MCP proxy routes.
