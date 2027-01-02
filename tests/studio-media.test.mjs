import test from "node:test";
import assert from "node:assert/strict";
import {
  classifyMediaFailure,
  extractMediaResult
} from "../worker/media-orchestrator.js";

test("OmniRoute media budget and quota failures stay explicit", () => {
  assert.equal(classifyMediaFailure(402), "budget_blocked");
  assert.equal(classifyMediaFailure(429), "quota_blocked");
  assert.equal(classifyMediaFailure(401), "provider_auth_blocked");
  assert.equal(classifyMediaFailure(503), "provider_unavailable");
});

test("music base64 response is recognized as an actual artifact", () => {
  const result = extractMediaResult({
    data: [{ b64_json: "SUQz", format: "mp3" }]
  }, "music");
  assert.equal(result.state, "artifact_returned_unverified");
  assert.equal(result.artifact.mime_type, "audio/mpeg");
  assert.equal(result.artifact.b64_json, "SUQz");
});

test("video URL response is recognized as an actual artifact", () => {
  const result = extractMediaResult({
    data: [{ url: "https://cdn.example.test/clip.mp4", format: "mp4" }]
  }, "video");
  assert.equal(result.state, "artifact_returned_unverified");
  assert.equal(result.artifact.url, "https://cdn.example.test/clip.mp4");
  assert.equal(result.artifact.mime_type, "video/mp4");
});

test("provider job id is pending, never falsely marked completed", () => {
  const result = extractMediaResult({ id: "provider-job-123" }, "video");
  assert.equal(result.state, "provider_pending");
  assert.equal(result.artifact, null);
});

test("empty provider response is not treated as a generated file", () => {
  const result = extractMediaResult({ data: [] }, "music");
  assert.equal(result.state, "invalid_provider_response");
  assert.equal(result.artifact, null);
});
