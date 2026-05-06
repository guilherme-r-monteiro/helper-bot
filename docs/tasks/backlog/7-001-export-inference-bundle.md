---
id: 7-001
title: ExportInferenceBundle use case
status: backlog
phase: 7
prd-ref: REQ-019
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Application-layer use case that takes a checkpoint and produces a deployable inference bundle: `policy.onnx`, `state-encoder.json`, `manifest.json`, plus the Node-side MCTS runtime artifacts referenced by 7-007. Entry point for the cross-language boundary defined in REQ-019. Per ADR-009 the bundle must support the full strength-tier range (REQ-021), which means it ships the ONNX network, the encoder schema, and the search code (Node-side PUCT MCTS + determinization sampler) — a network alone is no longer the whole deliverable.

## Context

### Read (required before starting)

- `docs/tech-stack/onnx.md#export-from-pytorch`
- `docs/tech-stack/onnx.md#inference-bundle-released-artifact`

### Write (every file that will change)

- `python/src/helperbot/application/usecases/export_inference_bundle.py` — `ExportInferenceBundle.execute(checkpoint_path, out_dir)`; runs `torch.onnx.export`; copies `state-encoder.json`; copies the Node-side MCTS runtime artifacts published by 7-007; writes `manifest.json` with version, run ID, git commit, eval summary, **mcts-runtime-version**, **strength-tier-config-version**
- `python/src/helperbot/infrastructure/cli/export_cmd.py` — `helperbot export --checkpoint <path> --out releases/<version>/`
- `python/tests/integration/infrastructure/test_export_bundle.py` — export a tiny model; assert ONNX, encoder, manifest, and Node-side MCTS bundle all present; assert manifest schema includes the new versioning fields

### Depends on

- 5-004, 6-008, 7-007

## Acceptance Criteria

- [ ] Bundle directory contains `policy.onnx`, `state-encoder.json`, `manifest.json`, and the Node-side MCTS runtime artifacts (specific filenames defined in 7-007)
- [ ] `manifest.json` schema validated (jsonschema check) and includes `mcts-runtime-version` and `strength-tier-config-version` fields
- [ ] ONNX file loads via `onnxruntime.InferenceSession` without error
- [ ] Given the same checkpoint, two consecutive export runs produce byte-identical bundles (deterministic build)

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure/test_export_bundle.py -v
```

Expected: passes.

## Notes
