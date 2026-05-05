---
id: 5-008
title: HUMAN CHECKPOINT — Smoke training works; reproducibility holds
status: backlog
phase: 5
prd-ref: REQ-004, REQ-008, REQ-017
created: 2026-05-05
updated: 2026-05-05
---

## Objective

End-of-Phase-5 human-validation checkpoint. Developer runs the smoke training, watches the metrics live, and confirms: (a) the training loop is doing what it claims to be doing, (b) the resulting bot is stronger than random, (c) reproducibility holds.

## Context

### Read (required before starting)

- All Phase 5 task files in `docs/tasks/completed/5-*.md`
- The latest run directory under `runs/`

### Write (every file that will change)

- `docs/tasks/completed/5-008-CHECKPOINT-training-works.md` — append `## Sign-off`
- `docs/status.md` — phase to 6

### Depends on

- 5-001 .. 5-007

## Acceptance Criteria

- [ ] Developer runs `helperbot train --config configs/train.smoke.yaml --seed 0` and observes metrics streaming
- [ ] Final checkpoint beats random ≥ 60% over a fresh `helperbot evaluate` run
- [ ] Run directory is inspectable and tells the full story (config, git commit, seed, metrics, summary)
- [ ] Reproducibility test (5-007) passes
- [ ] Developer signs off in this file's `## Sign-off` section

## Verification

```bash
cd python && uv run helperbot train --config configs/train.smoke.yaml --seed 0 && uv run helperbot evaluate --player-a checkpoint:runs/$(ls -1 runs/ | tail -1)/checkpoints/final --player-b random --games 200
```

Expected: training completes; eval shows ≥ 60% win rate. Developer signs off.

## Notes

**Human checkpoint.**
