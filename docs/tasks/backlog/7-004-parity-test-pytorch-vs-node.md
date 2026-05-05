---
id: 7-004
title: REQ-019 parity test — PyTorch vs Node ONNX outputs ≤ 1e-4
status: backlog
phase: 7
prd-ref: REQ-019
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Cross-language parity test: a fixed test state + a fixed bundle produces the same policy distribution and value within `1e-4` absolute tolerance whether run through PyTorch (Python) or onnxruntime-node (Node). This is the formal REQ-019 acceptance test.

## Context

### Read (required before starting)

- `python/src/helperbot/application/usecases/export_inference_bundle.py` (from 7-001)
- `node/src/inference/onnx-policy.js` (from 7-003)
- `docs/prd/full-prd.md#REQ-019`

### Write (every file that will change)

- `python/tests/e2e/test_pytorch_node_parity.py` — exports a tiny model; runs Python inference on a fixture state; subprocesses Node to run the same state through onnxruntime-node; asserts diffs ≤ 1e-4 elementwise on policy logits and value
- `node/tools/run-parity-eval.js` — small CLI taking `--bundle-dir --state-json`; writes prediction to stdout for the Python test to consume

### Depends on

- 7-001, 7-002, 7-003

## Acceptance Criteria

- [ ] Diff ≤ 1e-4 absolute tolerance on every output element
- [ ] If parity fails, the test prints both outputs side-by-side for debugging
- [ ] Test runs in ≤ 30 seconds

## Verification

```bash
cd python && uv run pytest tests/e2e/test_pytorch_node_parity.py -v
```

Expected: passes.

## Notes
