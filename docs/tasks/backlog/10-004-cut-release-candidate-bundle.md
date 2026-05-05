---
id: 10-004
title: Cut release-candidate ONNX bundle + tag v0.1.0
status: backlog
phase: 10
prd-ref: REQ-019
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Promote the model that passed REQ-012, REQ-013, REQ-014 to a tagged release-candidate. Export its ONNX bundle to `releases/v0.1.0/`, populate the manifest with the three acceptance evaluations, commit, and create a git tag.

## Context

### Read (required before starting)

- `python/src/helperbot/application/usecases/export_inference_bundle.py` (from 7-001)
- `releases/manifest.schema.json` (from 7-005)
- All three acceptance reports (10-001, 10-002, 10-003)

### Write (every file that will change)

- `releases/v0.1.0/policy.onnx`, `state-encoder.json`, `manifest.json` — committed
- `releases/v0.1.0/README.md` — release notes referencing the three acceptance reports
- Git tag `v0.1.0` (created locally; pushed to remote in the final checkpoint)

### Depends on

- 10-001, 10-002, 10-003, 7-001, 7-005

## Acceptance Criteria

- [ ] All bundle files committed
- [ ] Manifest validates against `releases/manifest.schema.json`
- [ ] Manifest references the three acceptance reports' git-committed paths
- [ ] Git tag `v0.1.0` exists locally

## Verification

```bash
cd python && uv run python -m helperbot.scripts.validate_release_bundle releases/v0.1.0 && git tag --list v0.1.0
```

Expected: validation exits 0; tag exists.

## Notes
