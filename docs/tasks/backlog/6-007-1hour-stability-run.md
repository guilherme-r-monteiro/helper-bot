---
id: 6-007
title: 1-hour stability training run (long-soak smoke)
status: backlog
phase: 6
prd-ref: REQ-014
created: 2026-05-05
updated: 2026-05-05
---

## Objective

A 1-hour AlphaZero training run with continuous interleaved self-play that completes cleanly (no crashes, no leaks, no degraded throughput) — gating Phase 6 closure. Provides the first realistic measurement of self-play throughput on this hardware.

## Context

### Read (required before starting)

- `python/configs/train.alphazero.yaml`
- `docs/decisions/006-node-subprocess-lifecycle.md`

### Write (every file that will change)

- `runs/<timestamp>/` — populated by the run (committed summary only; checkpoints are gitignored)
- `evaluations/phase-6-stability/report.md` — manually-curated summary: throughput observed, total games, error rate, promotion count, final eval-vs-heuristic
- (No new code; this task exercises existing code under realistic conditions)

### Depends on

- 6-006

## Acceptance Criteria

- [ ] Run completes 1 hour without crash
- [ ] Game-completion error rate < 1% (REQ-014 baseline)
- [ ] At least 1 promotion event observed
- [ ] Self-play throughput measured and documented in the phase-6 stability report

## Verification

```bash
cd python && uv run helperbot train --config configs/train.alphazero.yaml --seed 0 --max-duration 3600
```

Expected: completes; summary report generated.

## Notes
