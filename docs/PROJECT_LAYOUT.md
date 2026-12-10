# FMStar v2 — Project Layout and Separation

## Canonical source

- Repository: `fefeana/FMStar-`
- Development branch: `FMStar--v2`
- Primary UI: root `index.html`
- Primary Python server: root `server_3000.py`
- Render backend blueprint: `render.yaml`

The root `index.html` is the only canonical FMStar Studio interface. Production routing and UI work must build on this file; do not replace it with a standby interface.

## Keep separate — do not delete

| Path | Role | Handling |
|---|---|---|
| `FMStar-Studio/index.html` | Earlier standalone studio interface | Keep as legacy reference; do not wire into primary build yet |
| `fmstar-project/static/index.html` | Separate project UI | Keep as legacy reference; validate assets/API before any reuse |
| `music_app/index.html` | Small music prototype | Keep isolated; its current server returns mock audio metadata |
| `standby_layers/layer_1_omni_gifts/` | Gifts interface and assets | Preserve as an independent backup |
| `standby_layers/layer_2_samurai_music/` | Music mixer interface | Preserve as an independent backup |
| `standby_layers/layer_3_fmstar_audio/` | FMStar audio/poetry interface | Preserve as an independent backup |

The directories above are not interchangeable copies of one application. Some contain independent backends and assets. Do not move or delete their folders until dependencies, API routes, assets, and build/test coverage have been mapped.

## Protected scripts

The following scripts overwrite the canonical root UI and must not be used in normal builds or deployments:

- `switch_standby_layer.sh`
- `standby_layers/layer_*/activate.sh`

They copy a standby `index.html` over root `index.html` (and may copy to `public/index.html`). Treat them as manual legacy recovery tools only.

## Current runtime boundary

- Root app: Python server with the root `index.html`.
- `render.yaml`: one Python web service; it does not currently declare a separate MCP gateway service.
- `mcp_gateway_server.py`: a separate read-only MCP gateway process.
- OmniRoute: external Node service; its heap error must be diagnosed independently from the Python FMStar backend.
- OmniRoot: generation provider configuration is read by the backend, but the exact provider API contract must be verified before claiming live generation readiness.

## Safe build sequence

1. Keep the root UI and root Python API as the single active FMStar app.
2. Validate root UI scripts, Python syntax, route tests, and MCP gateway tests.
3. Inventory dependencies and assets for each legacy project.
4. Move/copy only verified reusable modules into named packages; preserve original paths until tests pass.
5. Build and smoke-test the primary app and MCP gateway separately.
6. Only after successful validation, create a ZIP archive of the legacy interfaces/layers and verify its contents.
7. Do not deploy or change the Render service configuration as part of a source-only organization commit.

## Non-goals for this phase

- No replacement of root `index.html`.
- No deletion of legacy folders.
- No automatic standby-layer activation.
- No production deploy, secrets change, or provider-generation claim.
