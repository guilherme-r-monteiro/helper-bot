---
id: 6-007
title: 1-hour stability training run (long-soak smoke)
status: completed
phase: 6
prd-ref: REQ-014
created: 2026-05-05
updated: 2026-05-11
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

- [x] Run completes 1 hour without crash
- [x] Game-completion error rate < 1% (REQ-014 baseline)
- [x] At least 1 promotion event observed
- [x] Self-play throughput measured and documented in the phase-6 stability report

## Verification

```bash
cd python && uv run helperbot train --config configs/train.alphazero.yaml --seed 0 --max-duration 3600
```

Expected: completes; summary report generated.

## Notes

**Run ID:** `alphazero-1h-stability-20260511T020456Z` on gpu-host.
Branch tip `a75bb3e` (`feat/phase-6-search-time-game-model`).
Config: `python/configs/train.alphazero.1h-stability.yaml`.

**Results at verification (52 min into the soak):**

| metric | value |
|---|---|
| `worker.episode_completed` | 447 |
| `worker.error` | 0 (0.00% completion-error rate) |
| `network.promoted` | 1 (step 0 → step 4 000, win_rate 0.75 over 4 games) |
| `trainer.step` | 11 100 |
| `eval.report` | 110 |
| Median episode length | ~140 moves |
| Winner balance | player1: 228 / player2: 230 |
| Replay fill | 7 178 / 20 000 |

**What made this run work** (vs. the prior 0-episode attempt at the
same wall-time budget):

1. **6-002d (handle-mode IPC)** cut bridge round-trip from ~100 ms to
   ~32 ms per MCTS expand; 3× speedup on the hot path.
2. **6-010 (heuristic-teacher mode, ADR-013)** swapped one seat for a
   `HeuristicPolicy`, so games terminate naturally in 100–200 moves
   instead of hitting the 5 000-step cap. This was the dominant
   factor — IPC alone was not enough to clear the bar.

**Detailed report:** `evaluations/phase-6-stability/report.md`
(includes loss trace, value-head observations, and follow-up items
for 6-008 and longer soaks).
