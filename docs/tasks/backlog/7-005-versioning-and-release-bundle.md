---
id: 7-005
title: Release-bundle versioning + manifest validation
status: backlog
phase: 7
prd-ref: REQ-019
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Establish the versioning scheme for release bundles (`releases/v0.1.0/`, etc.) and a `manifest.json` schema validated on every export. Release bundles are committed to git (small enough at ~1MB ONNX + JSON) so the repo history captures every shippable artifact.

## Context

### Read (required before starting)

- `python/src/helperbot/application/usecases/export_inference_bundle.py` (from 7-001)

### Write (every file that will change)

- `python/src/helperbot/domain/release_manifest.py` — `Manifest` dataclass; `validate(json) -> Manifest`
- `releases/manifest.schema.json` — JSON Schema for the manifest
- `python/tests/unit/domain/test_release_manifest.py` — schema round-trip + invalid-cases

### Depends on

- 7-001

## Acceptance Criteria

- [ ] Manifest must include: `version` (semver), `run_id`, `git_commit`, `eval_summary`, `card_pool_revision`, `created_at`
- [ ] Invalid manifest produces a clear validation error
- [ ] Versioning scheme is documented in `releases/README.md`

## Verification

```bash
cd python && uv run pytest tests/unit/domain/test_release_manifest.py -v
```

Expected: passes.

## Notes
