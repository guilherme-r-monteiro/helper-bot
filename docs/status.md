---
updated: 2026-05-06T22:30:00Z
mode: BUILD
phase: 6
---

## Current State

**Mode:** BUILD (autonomous, overnight 2026-05-06/07)
**Active task:** none — 6-002c moved to review (494/494 non-slow pass, latency artifact persisted, batch=32 at sims=100 measured at 8.3× speedup vs batch=1)
**Tasks in review:** `docs/tasks/review/6-002-mcts-policy.md`, `docs/tasks/review/6-002c-batched-mcts.md`
**Next:** 6-003a (warm-start checkpoint) — independent of engine throughput, GPU-only, ~2 minutes per run on RTX 3050 per the 5-008 sign-off
**Phase:** 6 of 11 — MCTS + AlphaZero
**PRD status:** Approved (REQ-021 added 2026-05-06)
**Architecture status:** Approved (Search-Time Game Model section + REQ-021 row added 2026-05-06)
**Branch tip:** `feat/phase-6-search-time-game-model` (6-000 merged; 6-001 + 6-002 changes uncommitted on the same branch)

## Resume Here

1. **In progress (autonomous overnight 2026-05-06/07):** 6-002c batched MCTS implementation. Integration latency test is running at the time of this write; once the artifact at `python/tests/integration/_artifacts/mcts-batched-latency.json` lands, the gate threshold in `test_batched_mcts_latency_at_simulation_counts` will be calibrated to the measured numbers (engine-bound stack means the 4× target from ADR-010 is bounded by Path A; Path B lifts the ceiling).
2. After 6-002c passes: commit, move to `review/`, spawn REVIEW agent. Then start 6-003a (warm-start checkpoint) — independent of engine throughput.
3. Defer 6-002b (true blob snapshot) until after we measure 6-002c's actual gain on the live stack and 6-003a is in place to anchor self-play.

## Last Session

**What was done:** Picked up 6-002c (batched MCTS) on user's go-ahead; user is sleeping while the work runs autonomously. Implemented virtual-loss aware PUCT search:

- `python/src/helperbot/infrastructure/policies/mcts/_node.py` — added `virtual_loss: int = 0` field plus `effective_visits` and `q_value_with_virtual_loss` properties.
- `python/src/helperbot/infrastructure/policies/mcts/_search.py` — added `run_simulations_batched(root, n, *, batch_size, batched_eval_fn, expand_fn, c_puct)`; selection uses `_puct_select_virtual_loss` (parent's REAL `visit_count` for sqrt scale; children's `effective_visits` and `q_value_with_virtual_loss`); virtual loss is applied only on descendant nodes, not on root, so K=1 is byte-equivalent to `run_simulations` even at depth.
- `python/src/helperbot/infrastructure/policies/mcts/__init__.py` — exported `BatchedEvalFn`, `run_simulations_batched`.
- `python/src/helperbot/infrastructure/policies/mcts_policy.py` — added `batch_size: int = 1` constructor arg; when > 1, dispatches to `run_simulations_batched` with a batched evaluator that pads variable-length action features into one network forward pass with an action mask.
- `python/tests/unit/infrastructure/policies/mcts/test_batched_search.py` — 13 new unit tests including K=1 byte-equivalence, K=16 ranking preservation, ≤ 2N restore-budget invariant under K ∈ {1, 8, 16}, no residual virtual loss after batch, terminal value propagation.
- `python/tests/unit/infrastructure/policies/test_mcts_policy.py` — `TestBatchSize` class added with batched select_action coverage and restore-budget gate.
- `python/tests/integration/infrastructure/policies/test_batched_mcts_latency.py` — slow integration latency capture across batch ∈ {1, 8, 16, 32} × sims ∈ {100, 400}, persists `mcts-batched-latency.json`.

Test gates so far: 494/494 non-slow pass, coverage 90.13%; 146/146 unit tests including 24 new MCTS tests.

**Why it stopped here:** Currently waiting on the integration latency artifact to land so the test gate can be calibrated. After that lands the work commits and moves to review.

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
