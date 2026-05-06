---
updated: 2026-05-06T17:00:00Z
mode: BUILD
phase: 6
---

## Current State

**Mode:** BUILD (Phase 6, gating spike concluded; ready for REVIEW agent and 6-001)
**Active task:** `docs/tasks/review/6-000-snapshot-restore-spike.md` (awaiting REVIEW agent verification)
**Phase:** 6 of 11 — MCTS + AlphaZero
**PRD status:** Approved (REQ-021 added 2026-05-06)
**Architecture status:** Approved (Search-Time Game Model section + REQ-021 row added 2026-05-06)
**Branch tip:** `feat/phase-6-search-time-game-model` — 6-000 implementation pending commit

## Resume Here

1. Run REVIEW for 6-000 by spawning the parallel REVIEW agent (per Parallel REVIEW Agent Protocol). Verification commands defined in `docs/tasks/review/6-000-snapshot-restore-spike.md`:
   - `cd python && uv run pytest tests/integration/infrastructure/adapters/test_snapshot_restore.py -v -m slow` (expect: 3 passed)
   - `cd python && uv run pytest tests/integration/infrastructure/adapters/test_snapshot_restore.py::test_thirty_turn_round_trip -v -m slow --count=10` (expect: 10/10 pass — `--count` flag not installed; iterate via shell loop)
2. On PASS, move 6-000 to `docs/tasks/completed/` and commit on `feat/phase-6-search-time-game-model`.
3. Re-scope 6-001 (PUCT MCTS impl) to consume the new `snapshot/restore` RPC and to amortize action-replay cost (tree reuse, root-only snapshots, NN-heavy / sim-light tuning, batched evaluations). Notes section of 6-000 enumerates the priority order.
4. Phase 6 chain after 6-000: 6-001 → 6-002 (perfect-info self-play) → 6-003 → 6-004 (AlphaZero loss) → 6-005 (eval-gated promotion) → 6-006 (continuous interleaved loop) → 6-007 (1-hour stability run) → 6-008 (HUMAN CHECKPOINT). 6-009 (determinization sampler) lands separately for the play-time variant.

## Phase 6 Spike Outcome (6-000)

**Decision: Path A committed as an action-replay implementation of the snapshot/restore RPC.**

- Acceptance: 3/3 tests pass; round-trip stable 10/10 iterations.
- Mechanism: `snapshot(handle)` returns `{schema, seed, sourceGameId, deckA, deckB, actions[]}`; `restore(blob)` re-instantiates `Game` with same seed/decks and replays the action log. Byte-equivalent state holds because both `Math.random` (mulberry32) and `crypto.randomUUID` (deterministic v4 from Math.random) are now patched at bridge load time.
- True deep-clone of `Game` was abandoned at the first probe: `v8.serialize` rejects functions, and keyteki has no native deserialize path back from `getSaveState`/`getState`/`getSummary`. Walking and reattaching the Game→Player→Card→ability graph is multi-week work; out of spike scope.
- Throughput characteristic: O(actions_from_root) per restore, not O(1). 6-001 must amortize via tree reuse and root-only snapshots. ADR-010 not needed (was scoped for the subprocess-pool variant of Path B).

## Phase 5 Recap

**What shipped (`feat/phase-5-neural-policy`, merged into `main` 2026-05-06):**

- 5-001 `PolicyValueNet` (`infrastructure.policies._network`): mean-pooled card embeddings → MLP trunk → pointer-style policy head + tanh value head. Default config <5M params; ≤50ms CPU forward.
- 5-002 `NeuralPolicy` (`infrastructure.policies.neural_policy`): wraps `PolicyValueNet` for argmax inference under `torch.no_grad()`; device-agnostic.
- 5-003 `ReplayBuffer` (`infrastructure.training.replay_buffer`): bounded ring + atomic JSONL persistence, deterministic seeded sampling.
- 5-004 `Checkpoint` + `ICheckpointStore` + `DiskCheckpointStore`: six-key checkpoint contract from `pytorch.md`, atomic save, strict shape match via `load_into`, traversal-blocked IDs.
- 5-005 `IRunRecorder` + `IMetricsSink` ports + `DiskRunRecorder` + thread-safe `JsonlMetricsSink` with bounded rotation.
- 5-006 `TrainPolicy` use case + `helperbot train` CLI + `train.smoke.yaml` (CPU canary). Imitation-learning-from-heuristic with CE on chosen action + value-MSE on terminal reward. ADR-002 named exception.
- 5-007 REQ-008 reproducibility e2e + ADR-008 (2pp tolerance over 200 games).
- 5-008 sign-off: 88% (44/50) vs random under `train.gpu-experiment.yaml` (200 games × 8000 steps × 192-dim hidden, CUDA on RTX 3050 6GB, ~2 min).

**Test totals at Phase 5 close:** 455 non-slow tests pass; project coverage 91.58%; ruff/format/mypy/lint-imports all green; 2 import-linter contracts kept.

**Test totals at end of 6-000:** 458 non-slow tests pass (3 new slow tests gated behind `-m slow`); project coverage 90.77%; ruff/format/mypy/lint-imports all green; 2 import-linter contracts kept; node vitest 43/43 pass.

## Blockers

- **REQ-003 (live thecrucible.online deployment)** — needs coordination with keyteki maintainers via Discord `#development`. Captured as Phase 9 task `9-001`. Not blocking Phase 6.

## Recent Decisions

| Decision | Rationale | Date |
|---|---|---|
| 6-000 — Path A committed via action-replay snapshot/restore RPC | True deep-clone of `Game` infeasible (`v8.serialize` rejects functions, no native deserialize). Action-replay satisfies the same RPC contract; byte-equivalence achieved by patching both `Math.random` and `crypto.randomUUID`. Cost is O(actions_from_root) — 6-001 must amortize | 2026-05-06 |
| Phase 5 sign-off (5-008) closed with the GPU experiment as the strength-bar evidence | The CPU smoke config was running ~0.04 epochs and could not produce a competitive bot. Scaling to 200 games × 8000 steps on GPU produces 88% wins vs random (44/50, CI [0.76, 0.94]) — well above the ≥60% bar | 2026-05-06 |
| ADR-009: search-time game model — perfect-info MCTS in self-play, determinized MCTS at play time, single `strength` runtime knob | Resolves the open question of how MCTS expands nodes when keyteki holds engine state in-process; encodes the cheating boundary architecturally; makes strength tiers a v1 product feature with no extra cost | 2026-05-06 |
| Phase 6 begins with a ≤ 1 week feasibility spike (`6-000`) for the snapshot/restore RPC; rest of Phase 6 gated on outcome | Bounds the project's largest unknown (does keyteki serialize?) before committing to weeks of MCTS implementation; failure mode is observable and recoverable (Path B fallback) | 2026-05-06 |
| 2pp win-rate tolerance over 200 games as the REQ-008 acceptance band (ADR-008) | Wilson CI at 200 games is ≈ ±7pp, so 2pp sits well inside the noise floor — passing the gate is real signal. Bit-equality is mechanically infeasible (CUDA atomicAdd, BLAS thread reorders) | 2026-05-06 |
