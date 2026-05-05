---
id: 7-003
title: Node onnx-policy.js — InferenceSession + policy/value extraction
status: backlog
phase: 7
prd-ref: REQ-019
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Node implementation of the inference-time policy: loads an ONNX session, runs the encoded state through it, returns policy logits + scalar value. This is what the live and local-lobby bridges will use.

## Context

### Read (required before starting)

- `docs/tech-stack/onnx.md#inference-in-node-live-play--local-lobby-adapters`
- `node/src/inference/encoder.js` (from 7-002)

### Write (every file that will change)

- `node/src/inference/onnx-policy.js` — exports `OnnxPolicy` class taking a bundle directory path; lazy-loads session; `predict(state) -> { policyLogits, value }`; argmax over legal actions
- `node/test/integration/onnx-policy.test.js` — load a real bundle (built from a tiny smoke checkpoint); run prediction; assert shape and finite values

### Depends on

- 7-001, 7-002

## Acceptance Criteria

- [ ] Session is created exactly once per `OnnxPolicy` instance, not per `predict` call (per `onnx.md` gotcha)
- [ ] `predict` is async (matches `onnxruntime-node` API)
- [ ] Output shapes match the bundle's manifest

## Verification

```bash
cd node && npx vitest run test/integration/onnx-policy.test.js
```

Expected: passes.

## Notes
