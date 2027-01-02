import test from "node:test";
import assert from "node:assert/strict";
import {
  STUDIO_STAGE_DEFINITIONS,
  buildStageManifest,
  classifyProviderFailure,
  parseModelJson,
  validateArtifactDescriptor
} from "../worker/studio-orchestrator.js";

test("pipeline includes every production stage and starts queued", () => {
  const stages = buildStageManifest();
  assert.equal(stages.length, STUDIO_STAGE_DEFINITIONS.length);
  assert.ok(stages.some((stage) => stage.id === "creative_direction"));
  assert.ok(stages.some((stage) => stage.id === "vocals"));
  assert.ok(stages.some((stage) => stage.id === "video"));
  assert.ok(stages.every((stage) => stage.status === "queued"));
});

test("OmniRoute quota and budget errors are classified without paid fallback", () => {
  assert.equal(classifyProviderFailure(402), "budget_blocked");
  assert.equal(classifyProviderFailure(429), "quota_blocked");
  assert.equal(classifyProviderFailure(503), "provider_unavailable");
});

test("creative plan parser requires scenes and continuity bible", () => {
  const valid = JSON.stringify({
    title: "ليلة",
    creative_bible: { protagonist: "شخصية", continuity_rules: ["ثبات الملابس"] },
    scenes: [{ scene_number: 1, duration_seconds: 5 }]
  });
  assert.equal(parseModelJson(valid).scenes.length, 1);
  assert.throws(() => parseModelJson('{"scenes":[]}'), /at least one scene/);
});

test("artifact validator rejects fake or malformed media descriptors", () => {
  assert.equal(validateArtifactDescriptor(null, "video").valid, false);
  assert.equal(validateArtifactDescriptor({
    url: "http://example.com/video.mp4", mime_type: "video/mp4", bytes: 100
  }, "video").reason, "https_required");
  assert.equal(validateArtifactDescriptor({
    url: "https://cdn.example.com/video.mp4", mime_type: "video/mp4", bytes: 100
  }, "video").valid, true);
  assert.equal(validateArtifactDescriptor({
    url: "https://cdn.example.com/video.mp4", mime_type: "video/mp4", bytes: 0
  }, "video").reason, "empty_artifact");
});
