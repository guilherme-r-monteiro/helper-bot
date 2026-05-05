---
id: 7-002
title: Node-side encoder.js — mirror Python schema-driven encoder
status: backlog
phase: 7
prd-ref: REQ-019
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Node implementation of the state encoder that reads `state-encoder.json` and produces tensors byte-identical to the Python encoder. This is the critical parity component for REQ-019.

## Context

### Read (required before starting)

- `python/src/helperbot/domain/encoding/encoder.py` (from 2-004)
- `python/src/helperbot/domain/encoding/schema.py` (from 2-003)
- `docs/tech-stack/onnx.md#inference-bundle-released-artifact`

### Write (every file that will change)

- `node/src/inference/encoder.js` — pure module; `encode(state, schema) -> Float32Array` (or similar typed array matching Python's tensor dtype)
- `node/test/unit/encoder.test.js` — unit tests on a fixed state + schema
- `node/test/integration/encoder-parity.test.js` — loads a fixture state + schema, encodes in JavaScript, compares byte-identically against a fixture Python output captured during 2-004

### Depends on

- 7-001

## Acceptance Criteria

- [ ] Node encoder produces byte-identical output to Python encoder on the same state + schema
- [ ] No dependency on `onnxruntime-node` (encoder is pure data transformation)

## Verification

```bash
cd node && npx vitest run test/unit/encoder.test.js test/integration/encoder-parity.test.js
```

Expected: passes.

## Notes
