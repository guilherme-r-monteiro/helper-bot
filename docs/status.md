---
updated: 2026-05-06T00:30:00Z
mode: BUILD
phase: 5
---

## Current State

**Mode:** BUILD (Phase 5 in progress on `feat/phase-5-neural-policy`)
**Active task:** none currently — 5-001 in review (background agent running); 5-002 unblocks once review passes
**Phase:** 5 of 11 — Neural policy network
**PRD status:** Approved
**Architecture status:** Approved

## Resume Here

1. Wait for the REVIEW agent on `docs/tasks/review/5-001-neural-policy-network.md` to finish.
2. **On PASS:** the agent moves the file to `docs/tasks/completed/`; commit a `chore(tasks): mark 5-001 as completed (review passed)` and start 5-002 by moving `docs/tasks/backlog/5-002-neural-policy-impl.md` → `active/`.
3. **On FAIL:** the agent moves the file back to `active/` with a `## Review Failure` section; address each item before continuing.
4. Phase 5 task chain remaining: 5-002 (NeuralPolicy wiring) → 5-003 (replay buffer) → 5-004 (checkpoint store) → 5-005 (run recorder + metrics) → 5-006 (`train_policy` skeleton) → 5-007 (reproducibility test) → 5-008 (HUMAN CHECKPOINT — training works).

## Last Session

**What was done:** 5-001 implemented on `feat/phase-5-neural-policy`. New `python/src/helperbot/infrastructure/policies/_network.py` defines `PolicyValueNet` (mean-pooled card embeddings → MLP trunk → pointer-style policy head + tanh value head) plus `NetworkConfig`, `count_parameters`, and observation/action encoders. 20 unit tests in `python/tests/unit/infrastructure/policies/test_network.py` cover shapes, gradient flow, seed determinism, ≤5M parameter budget, ≤50ms CPU latency, and malformed-input rejection. `torch>=2.5.0` (CPU build) added as a top-level dep; import-linter contract extended to allow `_network -> torch` (scoped to that single module). Full non-slow suite stays at 342 passed, 97.12% coverage; ruff/format/mypy/lint-imports all green. Committed as `24fdba0` (`feat(policy): PolicyValueNet with embedding trunk and pointer-style heads (task 5-001)`).

**Why it stopped here:** Review agent kicked off in parallel; await completion before committing the chore mark-complete and starting 5-002.

## Blockers

- **REQ-003 (live thecrucible.online deployment)** — needs coordination with keyteki maintainers via Discord `#development`. Captured as Phase 9 task `9-001`. Not blocking phases 5-8.

## Recent Decisions

| Decision | Rationale | Date |
|---|---|---|
| `_network.py` is the home of `PolicyValueNet`; carved out under the ADR-002 import-linter contract | Keeps `neural_policy.py` (the public Policy impl) thin and lets the network module be reused by `mcts_policy.py` later without widening the torch carve-out | 2026-05-06 |
| Action features for v1 are kept lightweight (kind, normalized card-vocab index, text hash, playable flag, location hash, payload size) | Phase 5 only needs forward-pass shape + grad flow; richer action encoding belongs to 5-002 / 6-001 once we know the MCTS interface | 2026-05-06 |
| `EvaluateBot` carries a per-state action blacklist that resets on state-hash change | Without it, deterministic policies (heuristic) loop forever on engine-rejected `playable: True` actions; first 200-game eval ran for 19 minutes and recorded all draws | 2026-05-05 |
| Heuristic at house-pick time ranks houses by `hand_count + 2 × ready_in_play_count` | Without `ready_in_play_count`, the bot played one card per turn and never reaped its in-play creatures; weighting reap potential 2× hand size empirically broke this trap (0/20 → 200/200) | 2026-05-05 |
| Phase 4 task verification commands include the full non-slow suite plus ruff/mypy/lint-imports, not just the per-file pytest | Per-file pytest runs trip the project-wide `--cov-fail-under=80` gate even though the full suite stays at >97% coverage | 2026-05-05 |
