---
updated: 2026-05-06T20:30:00Z
mode: REVIEW
phase: 6
---

## Current State

**Mode:** REVIEW (6-001 awaiting parallel verification agent)
**Active task:** 6-001 — MCTS implementation in `docs/tasks/review/6-001-mcts-implementation.md`
**Phase:** 6 of 11 — MCTS + AlphaZero
**PRD status:** Approved (REQ-021 added 2026-05-06)
**Architecture status:** Approved (Search-Time Game Model section + REQ-021 row added 2026-05-06)
**Branch tip:** `feat/phase-6-search-time-game-model` (6-000 already merged; 6-001 changes uncommitted on the same branch).

## Resume Here

1. Wait for the REVIEW agent on 6-001 to report PASS/FAIL.
2. On PASS: commit 6-001, then start `docs/tasks/backlog/6-002-mcts-policy.md` (perfect-info self-play; consumes the same RPC and inherits 6-001's amortization).
3. On FAIL: address the appended `## Review Failure` section in `docs/tasks/active/6-001-mcts-implementation.md`.

## Phase 6 Outcomes So Far

- **6-000 (completed):** Path A snapshot/restore RPC committed via action-replay implementation (3/3 tests pass; round-trip stable 10/10).
- **6-001 (in review):** PUCT MCTS module at `helperbot.infrastructure.policies.mcts` with `Node` / `run_simulations` / `make_replay_expand_fn`. Implements `STRATEGY = "tree-reuse-with-cached-snapshots"`. 11 new unit tests pass; full non-slow suite is 466/466 green; coverage 90.69%; ruff/format/mypy/lint-imports clean (the existing PyTorch-forbidden contract is kept — MCTS module imports no torch).

## Phase 5 Recap

(unchanged — see prior status entries; Phase 5 closed 2026-05-06 with `feat/phase-5-neural-policy` merged into main.)

## Blockers

- **REQ-003 (live thecrucible.online deployment)** — needs coordination with keyteki maintainers via Discord `#development`. Captured as Phase 9 task `9-001`. Not blocking Phase 6.

## Recent Decisions

| Decision | Rationale | Date |
|---|---|---|
| 6-001 — MCTS amortization strategy committed as `tree-reuse-with-cached-snapshots`; each child caches its snapshot blob the first time it is materialized | Restore cost is O(actions_from_root) per 6-000; caching child blobs at materialization keeps total restores ≤ N for N simulations (well below the ≤ 2N budget pinned by `test_expand_amortization.py`). The other amortization paths from 6-000 (NN-heavy/sim-light, batched evals) become tuning knobs rather than structural choices | 2026-05-06 |
| 6-000 — Path A committed via action-replay snapshot/restore RPC | True deep-clone of `Game` infeasible (`v8.serialize` rejects functions, no native deserialize). Action-replay satisfies the same RPC contract; byte-equivalence achieved by patching both `Math.random` and `crypto.randomUUID`. Cost is O(actions_from_root) — 6-001 must amortize | 2026-05-06 |
| Phase 5 sign-off (5-008) closed with the GPU experiment as the strength-bar evidence | The CPU smoke config was running ~0.04 epochs and could not produce a competitive bot. Scaling to 200 games × 8000 steps on GPU produces 88% wins vs random (44/50, CI [0.76, 0.94]) — well above the ≥60% bar | 2026-05-06 |
| ADR-009: search-time game model — perfect-info MCTS in self-play, determinized MCTS at play time, single `strength` runtime knob | Resolves the open question of how MCTS expands nodes when keyteki holds engine state in-process; encodes the cheating boundary architecturally; makes strength tiers a v1 product feature with no extra cost | 2026-05-06 |
| Phase 6 begins with a ≤ 1 week feasibility spike (`6-000`) for the snapshot/restore RPC; rest of Phase 6 gated on outcome | Bounds the project's largest unknown (does keyteki serialize?) before committing to weeks of MCTS implementation; failure mode is observable and recoverable (Path B fallback) | 2026-05-06 |
