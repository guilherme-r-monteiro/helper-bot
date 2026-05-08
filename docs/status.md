---
updated: 2026-05-08T02:30:00Z
mode: BUILD
phase: 6
---

## Current State

**Mode:** BUILD
**Active task:** none — picking up 6-006 (continuous interleaved loop) next
**Tasks in review:** none
**Recently completed (2026-05-07/08):** 6-002 MCTS policy, 6-002c batched MCTS, 6-003 self-play visits recording, 6-003a warm-start checkpoint, 6-004 AlphaZero loss, 6-004b MCTS data-collector CLI wiring, 6-005 eval-gated promotion
**Warm-start landed:** `runs/warm-start/v1/checkpoints/v1-final.pt` won 32/50 (64%) vs random in 50-game eval; manifest at `runs/warm-start/manifest.json` (committed)
**Phase:** 6 of 11 — MCTS + AlphaZero
**PRD status:** Approved (REQ-021 added 2026-05-06)
**Architecture status:** Approved (Search-Time Game Model section + REQ-021 row added 2026-05-06)
**Branch tip:** `feat/phase-6-search-time-game-model`

## Resume Here

1. **Next task:** 6-006 (continuous interleaved self-play + training loop, per ADR-004). Per-step plumbing for promotion already in place (6-005 added `should_promote`, the `eval.report` channel, and the eval-factory/opponent slots on `TrainPolicy`); 6-006 needs to (a) restructure `execute()` so self-play and training interleave instead of running sequentially, (b) introduce a worker pool / process boundary so promoted checkpoints actually swap in, (c) extend the eval gate from end-of-training to "every L training steps". 6-005's `_run_eval_gate` is the right hook to call periodically.
2. **MCTS end-to-end smoke landed (2026-05-07 23:09 BRT):** `helperbot train --config configs/train.alphazero.smoke.yaml --seed 0` finished cleanly. 1 self-play game produced 251 samples (251 moves × 4 sims = ~1000 bridge snapshot/restore round-trips), final_loss=3.378 with all four components emitted on `trainer.step`. The 6-004b factory wiring is therefore exercised end-to-end against the real node bridge, not just stubs. New config `python/configs/train.alphazero.smoke.yaml` is the canonical "does the wiring still work" test.
3. **Deferred (per ADR-010):** 6-002b (true blob snapshot) — wait for 6-005/6-006 to reveal whether the action-replay snapshot cost remains the bottleneck once self-play episodes are in flight.
4. **Pre-existing slow-test fix (2026-05-07):** `tests/e2e/test_reproducibility.py` was calling the post-5-008 signature of `_resolve_schema` without the `deck_pool=` kwarg; fix committed at `fca0a3a`. Not yet rerun (the test is `slow` and takes ~15 min); fix is mechanical.

## Last Session

**What was done (overnight 2026-05-06/07 → evening 2026-05-07):**

- 6-002c (batched MCTS) finished overnight: 13 unit tests, latency artifact, 8.5× speedup at sims=100/batch=32. Committed as `3afdd45`.
- 6-003a (warm-start checkpoint): manifest + integration test + runner script committed as `46a4f5d`; checkpoint produced 32/50 wins vs random.
- Three review tasks (6-002, 6-002c, 6-003a) verified and moved to `docs/tasks/completed/`; pre-existing reproducibility test fix committed as `fca0a3a`.
- 6-003 (RunSelfPlayEpisode adaptation): `_TrainingSample.mcts_visits` + `set_active_handle` wiring in `_play_one_game`; in-process stub-engine integration test. Committed as `f8c42b6`.
- 6-004 (AlphaZero loss): `alphazero_loss(...)` with cross-entropy on visits + MSE on terminal reward + L2; one-hot fallback for non-MCTS samples; `LossComponents` logged separately on `trainer.step`. Committed as `5423679`.
- 6-004b (MCTS CLI wiring): `data_collector_factory` slot on `TrainPolicy`, exclusivity invariant on `__post_init__`, lazy `MctsPolicy` import. 5 integration tests cover the factory resolver and exclusivity invariants.
- MCTS end-to-end smoke: `helperbot train --config configs/train.alphazero.smoke.yaml --seed 0` finished cleanly (1 game, 251 moves, ~1000 bridge snapshot/restore round-trips). Validates 6-004b against the real node bridge, not just stubs.
- 6-005 (eval-gated promotion): pure `should_promote(report, *, threshold, min_games)` + `PromotionDecision` dataclass; `eval_player_factory` + `eval_opponent` slots on `TrainPolicy`; end-of-training eval emits `eval.report` channel; CLI reads nested `eval:` block. 12 new tests (9 promotion unit + 3 eval-gate integration). Worker-reload-on-promotion semantics deferred to 6-006 since single-process trainer has no worker pool.

**Why it stopped here:** 6-005 done; 520 non-slow tests passing; ready for 6-006 (continuous interleaved loop).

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
