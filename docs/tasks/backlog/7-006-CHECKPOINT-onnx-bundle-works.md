---
id: 7-006
title: HUMAN CHECKPOINT — ONNX bundle works end-to-end
status: backlog
phase: 7
prd-ref: REQ-019, REQ-017
created: 2026-05-05
updated: 2026-05-05
---

## Objective

End-of-Phase-7 human-validation checkpoint. Developer exports a real bundle from a recent checkpoint, drops it into `releases/`, and confirms an end-to-end Node-only bot game runs cleanly with no Python in the loop. This is the closest the v1 work ever gets to real production behavior.

## Context

### Read (required before starting)

- All Phase 7 task files
- A representative bundle in `releases/`

### Write (every file that will change)

- `docs/tasks/completed/7-006-CHECKPOINT-onnx-bundle-works.md` — append `## Sign-off`
- `docs/status.md` — phase to 8

### Depends on

- 7-001 .. 7-005

## Acceptance Criteria

- [ ] `helperbot export` produces a valid bundle from a real checkpoint
- [ ] `node/tools/play-headless-vs-random.js --bundle releases/<version>/` (small Node CLI for this; create as part of this task) plays a full random-vs-bundle game using the in-process engine
- [ ] Parity test (7-004) passes on the exported bundle
- [ ] Developer signs off in this file's `## Sign-off` section

## Verification

```bash
cd python && uv run helperbot export --checkpoint runs/$(ls -1 runs/ | tail -1)/checkpoints/best --out releases/v0.1.0-rc1/
cd ../node && node tools/play-headless-vs-random.js --bundle ../releases/v0.1.0-rc1/
```

Expected: bundle written; Node game completes. Developer signs off.

## Notes

**Human checkpoint.**
