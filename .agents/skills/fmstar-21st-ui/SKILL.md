---
name: fmstar-21st-ui
description: Use 21st.dev to discover and evaluate UI components while preserving FMStar's approved Arabic RTL index.html interface and visual identity.
---

# 21st.dev UI workflow

- Use the 21st MCP endpoint `https://21st.dev/api/mcp` or the official CLI after local authentication.
- Search for components that fit the existing Star FM design; do not replace the page wholesale.
- Preserve root `index.html` as the primary UI and keep RTL, mobile layout, keyboard focus, and reduced-motion behavior.
- Prefer lightweight CSS glassmorphism and transforms over adding a heavy 3D runtime for decorative depth.
- Review component licensing, dependencies, accessibility, and bundle impact before adopting anything.
- Never claim a component was installed unless the code change and verification are complete.
