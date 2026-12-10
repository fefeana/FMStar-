# FMStar legacy archive

The active application is the repository-root `index.html` plus the root Python API.

Legacy interfaces and standby layers remain at their original paths during the build and validation phase. They are intentionally not copied over the primary UI and are not deleted.

After the canonical project and MCP gateway pass tests, create and verify a ZIP backup containing the selected legacy UI entrypoints and their required assets. Exclude secrets, local environment files, caches, build outputs, and dependency folders. Keep original source paths intact until the archive has been checked.

See `docs/PROJECT_LAYOUT.md` for the inventory and protected scripts.
