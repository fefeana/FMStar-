---
name: fmstar-image-to-video
description: Turn one user-provided image and a short description into a short creative video through FMStar and OmniRoute. Use for stories, songs, music, poetry, and general short-form video production.
---

# FMStar Image-to-Video Production Skill

## Product boundary

FMStar has one focused user journey: upload an image, write a description, and request a short video. Do not add unrelated product sections, duplicate interfaces, or expose provider/model selection to the user.

## Workflow

1. Validate that an image was supplied and the description is non-empty. Preserve the original image; do not silently replace it.
2. Classify the requested output as story, song, music, poetry/performance, or general short video.
3. Send the text-planning task through the configured OmniRoute gateway. Ask it for a concise scene plan, duration, visual continuity notes, camera/motion directions, dialogue/lyrics where relevant, and audio requirements.
4. Select only a configured and healthy media provider for each required stage. Never treat an MCP documentation server as a media engine or a listing of tools as proof of GPU capacity.
5. Estimate any provider credit/cost before generation. If a charge may occur, stop and obtain explicit user approval. Never enable automatic top-up.
6. Generate or animate the visual scenes using the image/video provider. Keep characters and visual identity consistent with the supplied image where permitted.
7. Create original speech, singing, or music, or use assets with a verified compatible license. Do not imitate a real artist's voice or identity.
8. Assemble and render through the approved montage engine. Verify the final file exists, has a supported video container, non-zero duration, readable streams, and a playable preview.
9. Return the actual video or an honest failure state. A text plan, prompt, storyboard, or job ID is not a completed video.

## Safety

- Allow ordinary romance, stories, singing, dancing, comedy, and simple or unusual creative ideas.
- Block pornographic or sexually explicit production, sexual exploitation, non-consensual intimate imagery, and any sexual content involving minors.
- Block unauthorized impersonation or voice cloning of real people.
- Run safety checks before generation and on generated outputs; do not rely on the prompt alone.
- Use security testing tools only against FMStar assets or targets with explicit authorization.

## Resource policy

- Prefer free/open-source and user-owned compute where available, but never claim a free quota is unlimited or guaranteed.
- Keep Render Free as a lightweight API/control plane; send heavy rendering to a suitable external or local worker.
- Do not download model weights or install GPU-heavy dependencies into the core web service.
- Route tasks through OmniRoute; do not fan out duplicate jobs to multiple providers.
- Record provider, model, estimated cost, duration, and final status without logging secrets or sensitive image contents.
