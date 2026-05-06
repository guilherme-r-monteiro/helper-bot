---
updated: 2026-05-06T14:45:00Z
mode: BUILD
phase: 6
---

## Current State

**Mode:** BUILD (Phase 5 closed and signed off; ready to begin Phase 6 from a fresh branch)
**Active task:** none — Phase 6 first task is `docs/tasks/backlog/6-000-snapshot-restore-spike.md`
**Phase:** 6 of 11 — MCTS + AlphaZero (gated on the 6-000 spike per ADR-009)
**PRD status:** Approved (REQ-021 added 2026-05-06)
**Architecture status:** Approved (Search-Time Game Model section + REQ-021 row added 2026-05-06)
**Branch tip:** `main` after `--no-ff` merge of `feat/phase-5-neural-policy`; cut `feat/phase-6-search-time-game-model` for Phase 6 work.

## Resume Here

1. `git checkout main && git pull` (Phase 5 already merged with `--no-ff`).
2. `git checkout -b feat/phase-6-search-time-game-model` (the branch may already exist if cut at the end of the previous session — verify with `git branch -a`).
3. Read `docs/tasks/backlog/6-000-snapshot-restore-spike.md`, move it to `active/`, and execute it. This is the **gating spike** — the rest of Phase 6 (`6-001` through `6-008`, plus `6-009-determinization-sampler.md`) only proceeds after `6-000` concludes with **Path A** committed (engine snapshot/restore RPC works) or **Path B** fallback explicitly invoked (replay-from-root inside a worker subprocess).
4. Phase 6 task chain after 6-000: 6-001 (MCTS impl) → 6-002 (MCTS Policy, perfect-info self-play variant) → 6-003 (self-play episode with MCTS) → 6-004 (AlphaZero loss) → 6-005 (eval-gated promotion) → 6-006 (continuous interleaved loop) → 6-007 (1-hour stability run) → 6-008 (HUMAN CHECKPOINT — AlphaZero stable). Then 6-009 (determinization sampler) lands separately for the play-time variant.

## Phase 5 Recap

**What shipped (`feat/phase-5-neural-policy`, merged into `main` 2026-05-06):**

- 5-001 `PolicyValueNet` (`infrastructure.policies._network`): mean-pooled card embeddings → MLP trunk → pointer-style policy head + tanh value head. Default config <5M params; ≤50ms CPU forward.
- 5-002 `NeuralPolicy` (`infrastructure.policies.neural_policy`): wraps `PolicyValueNet` for argmax inference under `torch.no_grad()`; device-agnostic.
- 5-003 `ReplayBuffer` (`infrastructure.training.replay_buffer`): bounded ring + atomic JSONL persistence, deterministic seeded sampling.
- 5-004 `Checkpoint` + `ICheckpointStore` + `DiskCheckpointStore` (`application.ports.checkpoint_store`, `infrastructure.adapters.disk_checkpoint_store`): six-key checkpoint contract from `pytorch.md`, atomic save, strict shape match via `load_into`, traversal-blocked IDs.
- 5-005 `IRunRecorder` + `IMetricsSink` ports + `DiskRunRecorder` + thread-safe `JsonlMetricsSink` with bounded rotation.
- 5-006 `TrainPolicy` use case + `helperbot train` CLI + `train.smoke.yaml` (CPU canary). Imitation-learning-from-heuristic with CE on chosen action + value-MSE on terminal reward. ADR-002 named exception.
- 5-007 REQ-008 reproducibility e2e + ADR-008 (2pp tolerance over 200 games).
- 5-008 sign-off: 88% (44/50) vs random under `train.gpu-experiment.yaml` (200 games × 8000 steps × 192-dim hidden, CUDA on RTX 3050 6GB, ~2 min). The earlier "observation strips current_phase / active_house" diagnosis turned out wrong — the observation carries enough signal at a real training budget. No `5-009-enrich-observation` follow-up needed.

**Phase 5 sign-off side effects:**

- `torch>=2.5.0` upgraded from CPU wheel to default PyPI wheel (CUDA-enabled).
- `TrainConfig.device` (`"auto"` / `"cpu"` / `"cuda"`); `_train_one_step` now batches via padded action features + mask, moves tensors to device per batch; checkpoints save as CPU tensors for portability.
- `helperbot evaluate --player-a checkpoint:<path>` URI added (path or directory; finds sibling `config.json`, reconstructs `PolicyValueNet`, loads via `DiskCheckpointStore.load + load_into`).
- Run directories are now self-contained at `runs/<run-id>/{config.json, git-commit, seed, summary.json, metrics.jsonl, checkpoints/<id>-final.pt}`. `DiskRunRecorder.start_run` mkdir(`exist_ok=True`); refuses only on existing recorder artifacts (so other adapters can populate subdirs).
- `DiskRunRecorder` writes `config.json` (lossless) instead of the lossy hand-rolled `config.yaml`. The reload path prefers `config.json`.
- `train_cmd` minimal YAML loader handles block-list syntax (`- item`), and `_resolve_deck_pool` accepts either inline card-ID arrays or paths to JSON deck files; missing `encoding_cards` is auto-derived from the deck-pool union.
- `evaluate_cmd._load_deck_pool` auto-detects a flat card-ID list and treats it as a single-deck pool.
- ADR-009 (search-time game model) and REQ-021 (strength dial) decided in PLAN mode at the close of Phase 5; tasks `6-000`, `6-009`, `7-007`, `8-005`, `9-002a` added; `6-001/6-002/7-001/9-001/9-002` aligned with ADR-009.

**Test totals at Phase 5 close:** 455 non-slow tests pass; project coverage 91.58% (above the 80% gate; lower vs Phase 4's 97% because newly-tracked engine adapters, the training package, and the application/ports tree all count toward coverage now); ruff/format/mypy/lint-imports all green; 2 import-linter contracts kept, 0 broken.

## Blockers

- **REQ-003 (live thecrucible.online deployment)** — needs coordination with keyteki maintainers via Discord `#development`. Captured as Phase 9 task `9-001`. Not blocking Phase 6.
- **6-000 spike outcome (Path A vs Path B)** — gates the rest of Phase 6. The spike has a ≤ 1 week budget and a documented Path B fallback (replay-from-root). Not yet scoped beyond the task file.

## Recent Decisions

| Decision | Rationale | Date |
|---|---|---|
| Phase 5 sign-off (5-008) closed with the GPU experiment as the strength-bar evidence | The CPU smoke config was running ~0.04 epochs and could not produce a competitive bot. Scaling to 200 games × 8000 steps on GPU produces 88% wins vs random (44/50, CI [0.76, 0.94]) — well above the ≥60% bar | 2026-05-06 |
| ADR-009: search-time game model — perfect-info MCTS in self-play, determinized MCTS at play time, single `strength` runtime knob | Resolves the open question of how MCTS expands nodes when keyteki holds engine state in-process; encodes the cheating boundary architecturally; makes strength tiers a v1 product feature with no extra cost | 2026-05-06 |
| Phase 6 begins with a ≤ 1 week feasibility spike (`6-000`) for the snapshot/restore RPC; rest of Phase 6 gated on outcome | Bounds the project's largest unknown (does keyteki serialize?) before committing to weeks of MCTS implementation; failure mode is observable and recoverable (Path B fallback) | 2026-05-06 |
| 2pp win-rate tolerance over 200 games as the REQ-008 acceptance band (ADR-008) | Wilson CI at 200 games is ≈ ±7pp, so 2pp sits well inside the noise floor — passing the gate is real signal. Bit-equality is mechanically infeasible (CUDA atomicAdd, BLAS thread reorders) | 2026-05-06 |
| `_network.py` is the home of `PolicyValueNet`; train_policy crosses the layer boundary into infrastructure | Keeps `neural_policy.py` thin and avoids duplicating the network module. Permitted via a single layered `ignore_imports` (no broader relaxation); aligned with ADR-002's named training-loop exception | 2026-05-06 |
