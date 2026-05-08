---
updated: 2026-05-07T15:30:00Z
mode: BUILD
phase: 6
---

## Current State

**Mode:** BUILD
**Active task:** none — picking up 6-003 (RunSelfPlayEpisode adaptation for MCTS) next
**Tasks in review:** none
**Recently completed (2026-05-07):** 6-002 MCTS policy, 6-002c batched MCTS, 6-003a warm-start checkpoint
**Warm-start landed:** `runs/warm-start/v1/checkpoints/v1-final.pt` won 32/50 (64%) vs random in 50-game eval; manifest at `runs/warm-start/manifest.json` (committed)
**Phase:** 6 of 11 — MCTS + AlphaZero
**PRD status:** Approved (REQ-021 added 2026-05-06)
**Architecture status:** Approved (Search-Time Game Model section + REQ-021 row added 2026-05-06)
**Branch tip:** `feat/phase-6-search-time-game-model` (6-002 + 6-002c + 6-003a all merged on this branch; 46a4f5d is the most recent feature commit)

## Resume Here

1. **Next task:** 6-003 (RunSelfPlayEpisode adaptation for MCTS). Move `docs/tasks/backlog/6-003-selfplay-episode-with-mcts.md` → `docs/tasks/active/`, read its Context → Read section, then implement. With 6-003a in place, this task can use the warm-start checkpoint as the starting policy for self-play episodes.
2. **Deferred (per ADR-010):** 6-002b (true blob snapshot) — wait for 6-003+ to reveal whether the action-replay snapshot cost remains the bottleneck once self-play episodes are in flight.
3. **Pre-existing slow-test fix (2026-05-07):** `tests/e2e/test_reproducibility.py` was calling the post-5-008 signature of `_resolve_schema` without the `deck_pool=` kwarg; updated to derive `deck_pool` via `_resolve_deck_pool` like `train_cmd.run` does. Not yet rerun (the test is `slow` and takes ~15 min); fix is mechanical.

## Last Session

**What was done (overnight 2026-05-06/07 → morning 2026-05-07):**

- 6-002c (batched MCTS) finished overnight: 13 unit tests covering K=1 byte-equivalence, K=16 ranking preservation, ≤ 2N restore-budget invariant; latency artifact at `python/tests/integration/_artifacts/mcts-batched-latency.json` shows 8.5× speedup at sims=100/batch=32 and 1.54× at sims=400/batch=32. Committed as `3afdd45`.
- 6-003a (warm-start checkpoint) ran overnight and produced `runs/warm-start/v1/checkpoints/v1-final.pt` with 32/50 wins vs random. Manifest committed; checkpoint gitignored. Committed as `46a4f5d` after fixing the `runs/` → `runs/*` gitignore pattern (so the `!runs/warm-start/` negation actually fires) and adding type/lint cleanups to the new test.
- All three review tasks (6-002, 6-002c, 6-003a) verified and moved to `docs/tasks/completed/`. Review notes appended to each.
- Pre-existing slow-test bug found in `tests/e2e/test_reproducibility.py` (calls `_resolve_schema(config_payload)` without `deck_pool=`); fix applied but not yet rerun.

**Why it stopped here:** Three review tasks resolved + commit landed; ready to pick up 6-003 RunSelfPlayEpisode adaptation.

## Blockers

- **REQ-003 (live thecrucible.online deployment)** — needs coordination with keyteki maintainers via Discord `#development`. Captured as Phase 9 task `9-001`. Not blocking Phase 6.

## Recent Decisions

| Decision | Rationale | Date |
|---|---|---|
| ADR-010: search-state snapshot strategy revisited — true blob snapshot + batched MCTS | Action-replay restore + GPU-idle MCTS makes per-game wall time 20-30 min on RTX 3050; bulk self-play (6-006/6-007) is infeasible without throughput investment. Combined gain 15-65× per game; both techniques standard in the AlphaZero literature | 2026-05-06 |
| 6-002 acceptance amended — drop random-weight H2H strength claim; add wiring smoke | Random-weight 50-game H2H is statistically noisy and engine-bound (~3-4 hours on this hardware). Strength evidence belongs in 6-005 vs a trained baseline | 2026-05-06 |
| 6-001 — MCTS amortization strategy committed as `tree-reuse-with-cached-snapshots`; each child caches its snapshot blob the first time it is materialized | Restore cost is O(actions_from_root) per 6-000; caching child blobs at materialization keeps total restores ≤ N for N simulations (well below the ≤ 2N budget pinned by `test_expand_amortization.py`). The other amortization paths from 6-000 (NN-heavy/sim-light, batched evals) become tuning knobs rather than structural choices | 2026-05-06 |
| 6-000 — Path A committed via action-replay snapshot/restore RPC | True deep-clone of `Game` infeasible (`v8.serialize` rejects functions, no native deserialize). Action-replay satisfies the same RPC contract; byte-equivalence achieved by patching both `Math.random` and `crypto.randomUUID`. Cost is O(actions_from_root) — 6-001 must amortize | 2026-05-06 |
| ADR-009: search-time game model — perfect-info MCTS in self-play, determinized MCTS at play time, single `strength` runtime knob | Resolves the open question of how MCTS expands nodes when keyteki holds engine state in-process; encodes the cheating boundary architecturally; makes strength tiers a v1 product feature with no extra cost | 2026-05-06 |
