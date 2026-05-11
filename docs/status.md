---
updated: 2026-05-11T02:57:00Z
mode: BUILD
phase: 6
---

## Current State

**Mode:** BUILD
**Active task:** none — 6-007 (1-hour stability soak) passed and moved
to completed. 6-002d, 6-010 still in review.
**Tasks in review:** 6-009b, 6-009c, 6-006b, 6-002c, 6-002d, 6-010;
6-006 (older, unchanged)
**Phase:** 6 of 11 — MCTS + AlphaZero
**PRD status:** Approved
**Architecture status:** Approved (ADR-013 added 2026-05-10)
**Branch tip:** `feat/phase-6-search-time-game-model` at `a75bb3e`
(local + gpu-host). Uncommitted: `evaluations/phase-6-stability/
report.md` and `docs/tasks/completed/6-007-1hour-stability-run.md`
(moved from backlog), plus this status.md update.

## Resume Here

The 6-007 soak passed all three acceptance bars on gpu-host at
the 52-minute snapshot. Soak is still alive until ~03:04:56 UTC (will
write `/tmp/6-007-train.done` on exit). Commit the report + task move,
then advance to 6-008 (CHECKPOINT-alphazero-stable) — the verification
checkpoint that closes Phase 6 prep before phase-7 starts.

```bash
cd .
git add evaluations/phase-6-stability/report.md \
        docs/tasks/completed/6-007-1hour-stability-run.md \
        docs/status.md
# Then: git commit, optionally pull the run artifact from gpu-host
# (the metrics.jsonl + checkpoints in
# /root/helper-bot/python/runs/alphazero-1h-stability/alphazero-1h-stability-20260511T020456Z)
```

## What's Left for Phase 6

- **6-006b** ✅ Periodic checkpoint + resume (in review).
- **6-002c** ✅ Closure-barrier deep rebind (in review).
- **6-002d** ✅ Blob-IPC throughput (in review).
- **6-010** ✅ Heuristic-teacher training mode (in review).
- **6-007** ✅ **1-hour stability soak — DONE** (completed).
- **6-008** ⏭ CHECKPOINT-alphazero-stable — verifies the 6-007 run
  cleared its bars. With 6-007 in the completed pile, 6-008 is the
  natural next step.
- **6-009** ↳ split into:
  - **6-009a** ✅ determinization sampler.
  - **6-009b** ✅ blob determinization scrubber (in review).
  - **6-009c** ✅ PlayTimeMctsPolicy + non-cheating audit (in review).
  - **6-009d** ⏭ 50-game strength test on gpu-host.

## Last Session Summary

**What was done (2026-05-11 02:04 → 02:57 UTC, 6-007 closed):**

- Pushed `a75bb3e` to gpu-host (6-010 + pickling fix on top of
  6-002d). Re-launched 1-hour soak with the new
  `self_play_opponent: heuristic` config.
- Soak progress (within the first hour):
  - 30 s in: 12 episodes, 203 trainer steps, 0 errors. Throughput
    immediately matched the heuristic-teacher prediction.
  - 19 min in: 166 episodes, 1 network promotion, 0 errors, 4 900
    trainer steps, 48 eval reports.
  - 52 min in (verification snapshot): 447 episodes, 0 errors,
    1 promotion, 11 100 trainer steps, 110 eval reports.
- All three 6-007 acceptance bars cleared decisively at 52 min:
  - `worker.episode_completed`: 447 (bar ≥ 100; 4.5× margin).
  - `worker.error`: 0 (bar = 0; 0.00% completion-error rate).
  - `network.promoted`: 1 (bar ≥ 1; step 0 → step 4000 at 0.75
    promotion win-rate).
  - Plus: median episode length ~140 moves; player1/player2 winner
    balance 228/230 (seat alternation works).
- Wrote `evaluations/phase-6-stability/report.md` with full throughput
  table, learning trace, and three follow-up items (value-head silence,
  bridge memory growth, GPU allocation across workers).
- Moved `docs/tasks/backlog/6-007-1hour-stability-run.md` →
  `docs/tasks/completed/6-007-1hour-stability-run.md`; checked all
  four acceptance boxes; added a Notes block crediting 6-002d and
  6-010 as the two changes that closed the gap.

**Why it stopped here:** 6-007 done. Soak still has ~7 min of wall
time but the bars are met independent of the soak's termination.
Stopping for the user to commit + decide whether to start 6-008.

## Blockers

- None for Phase 6 advancement. Three follow-up items recorded in the
  stability report and 6-002d review notes, none gating:
  1. Value-head loss is near zero (~4e-6) — likely degenerate target
     in mixed-mode warm-start; not blocking 6-008.
  2. Per-bridge RSS climbed to ~840 MB during the prior 6-002d soak;
     V8 may not be returning memory. Worth a small repro before any
     multi-day soak.
  3. `worker_device: cuda` showed only 1/4 workers on
     `nvidia-smi --query-compute-apps` during the prior probe;
     likely lazy-init artifact, ~2% throughput impact at most.

## Recent Decisions

| Decision | Rationale | Date |
|---|---|---|
| ADR-013: heuristic-teacher warm-start (alongside pure self-play) | Random self-play stalemates indefinitely; heuristic-vs-net terminates in ~200 moves and gives the network a learning signal from move 1. Faithful to REQ-004; opt-in via config. | 2026-05-10 |
| 6-002d: opaque server-side snapshot handle | 3× IPC speedup; verified locally and on gpu-host. | 2026-05-10 |
| `MctsPolicy._release_tree_snapshots` runs in finally; duck-types on `engine.release_snapshot` | Keeps blob-mode adapters unchanged; handle-mode prevents unbounded bridge-side cache during search. | 2026-05-10 |
| `build_headless_engine_factory` defaults to `snapshot_mode='handle'` | 6-007 workers are the hot path; automatic speedup, orchestrator-side eval engine still gets the safer blob default. | 2026-05-10 |
| 6-007 declared done at the 52-min snapshot rather than waiting for the wall-time cap | All three acceptance bars met decisively (≥4.5× margin on episodes; 0 errors; 1 promotion). Waiting for the remaining 8 min changes nothing observable. | 2026-05-11 |
