---
updated: 2026-05-06T22:30:00Z
mode: BUILD
phase: 6
---

## Current State

**Mode:** BUILD (awaiting decision on next task: 6-002b vs 6-002c vs 6-003a)
**Active task:** none — 6-002 moved to `docs/tasks/review/6-002-mcts-policy.md` (476/476 non-slow pass, 3/3 slow integration pass, coverage 90.09%); REVIEW agent pending
**Phase:** 6 of 11 — MCTS + AlphaZero
**PRD status:** Approved (REQ-021 added 2026-05-06)
**Architecture status:** Approved (Search-Time Game Model section + REQ-021 row added 2026-05-06)
**Branch tip:** `feat/phase-6-search-time-game-model` (6-000 merged; 6-001 + 6-002 changes uncommitted on the same branch)

## Resume Here

1. Run the amended 6-002 wiring smoke locally (`uv run pytest tests/integration/infrastructure/policies/test_mcts_policy.py -v -m slow`) to confirm it passes in a few minutes; on PASS, run the full quality-gate suite, commit 6-002, move task file to `review/`, spawn the parallel REVIEW agent.
2. Begin 6-002b (true blob snapshot) — start by reading `node/src/bridge/in-process-engine.js` to inventory the keyteki object graph (Game / Player / Card / EffectEngine / GameRouter / Effect) and design the constructor registry; first deliverable is `node/src/bridge/blob-snapshot.js` with `buildBlobSnapshot` + `restoreFromBlob` and a unit test at action depth 0.
3. After 6-002b passes its parity gate, do 6-002c (batched MCTS) and 6-003a (warm-start checkpoint) in parallel — they touch independent code paths.

## Last Session

**What was done:** Captured ADR-010 (`docs/decisions/010-search-state-snapshot-strategy.md`) committing Phase 6 to true blob snapshot + batched MCTS; created task files `6-002b-true-blob-snapshot.md`, `6-002c-batched-mcts.md`, `6-003a-warm-start-checkpoint.md` in `docs/tasks/backlog/`; amended 6-002's acceptance criteria to retire the random-weight head-to-head strength claim and replace it with a wiring smoke (`test_mcts_policy_wiring_smoke_full_games` over 4 full games at 16 sims). The H2H run from the prior session was killed at 6/50 games — the partial progress JSON is preserved at `python/tests/integration/_artifacts/mcts-h2h-progress.json` for the record.

**Why it stopped here:** Natural break before the next implementation block. ADR + task files in place; ready to commit 6-002 amendment and start on 6-002b.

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
