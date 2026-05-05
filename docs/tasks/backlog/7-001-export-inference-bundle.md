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

Application-layer use case that takes a checkpoint and produces a deployable inference bundle: `policy.onnx`, `state-encoder.json`, `manifest.json`. Entry point for the cross-language boundary defined in REQ-019.

## Context

### Read (required before starting)

- `docs/tech-stack/onnx.md#export-from-pytorch`
- `docs/tech-stack/onnx.md#inference-bundle-released-artifact`

### Write (every file that will change)

- `python/src/helperbot/application/usecases/export_inference_bundle.py` — `ExportInferenceBundle.execute(checkpoint_path, out_dir)`; runs `torch.onnx.export`; copies `state-encoder.json`; writes `manifest.json` with version, run ID, git commit, eval summary
- `python/src/helperbot/infrastructure/cli/export_cmd.py` — `helperbot export --checkpoint <path> --out releases/<version>/`
- `python/tests/integration/infrastructure/test_export_bundle.py` — export a tiny model; assert all three files present; assert manifest schema

### Depends on

- 5-004, 6-008

## Acceptance Criteria

- [ ] Bundle directory contains exactly `policy.onnx`, `state-encoder.json`, `manifest.json`
- [ ] `manifest.json` schema validated (jsonschema check)
- [ ] ONNX file loads via `onnxruntime.InferenceSession` without error

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure/test_export_bundle.py -v
```

Expected: passes.

## Notes
