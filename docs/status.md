---
updated: 2026-05-06T01:30:00Z
mode: BUILD
phase: 5
---

## Current State

**Mode:** BUILD (Phase 5 implementation complete on `feat/phase-5-neural-policy`; awaiting human sign-off on 5-008 + 5-007 review)
**Active task:** `docs/tasks/active/5-008-CHECKPOINT-training-works.md` — HUMAN CHECKPOINT
**Phase:** 5 of 11 — Neural policy network (skeleton)
**PRD status:** Approved
**Architecture status:** Approved

## Resume Here

1. **(Background)** Wait for the 5-007 review agent to finish. On PASS the file moves to `docs/tasks/completed/5-007-reproducibility-test.md`; commit a `chore(tasks): mark 5-007 as completed (review passed)` and proceed.
2. **(Human required for 5-008)** From `python/`:
   ```bash
   uv run helperbot train --config configs/train.smoke.yaml --seed 0
   uv run helperbot evaluate --player-a checkpoint:runs/$(ls -1 runs/ | tail -1)/checkpoints/final --player-b random --games 200
   ```
   Confirm: training completes, metrics stream, run dir is fully populated, eval shows ≥ 60% win rate. Then run the slow reproducibility test:
   ```bash
   uv run pytest tests/e2e/test_reproducibility.py -v -m slow
   ```
   On all green, append `## Sign-off` to `docs/tasks/active/5-008-CHECKPOINT-training-works.md`, move it to `completed/`, and commit `chore(phase-5): sign off 5-008 checkpoint and close phase 5`.
3. **(Phase boundary)** Per the project's commit-per-phase memory: `git checkout main && git merge --no-ff feat/phase-5-neural-policy && git checkout -b feat/phase-6-mcts-and-alphazero`, then begin Phase 6 with `docs/tasks/backlog/6-001-mcts-implementation.md`.

## Last Session

**What was done:** Phase 5 implementation shipped on `feat/phase-5-neural-policy` (8 commits): 5-001 (`PolicyValueNet` with embedding trunk + pointer-style policy head + tanh value head; `_network.py`), 5-002 (`NeuralPolicy` wrapping the network for argmax inference at `torch.no_grad()`), 5-003 (`ReplayBuffer` bounded ring with atomic JSONL persistence), 5-004 (`Checkpoint` value object + `ICheckpointStore` port + `DiskCheckpointStore` adapter with strict-shape `load_into`), 5-005 (`IRunRecorder` + `IMetricsSink` ports + `DiskRunRecorder` + thread-safe `JsonlMetricsSink` with bounded rotation), 5-006 (`TrainPolicy` use case with imitation-learning-from-heuristic, `helperbot train` argparse subcommand, smoke YAML config + minimal YAML loader, 26 unit tests, slow integration smoke test), 5-007 (REQ-008 reproducibility e2e test + ADR-008 documenting the 2pp tolerance band over 200 games). Reviewer agents passed 5-001 through 5-006 (5-005 also confirmed lock-spans-rotate correctness; 5-007 review is in flight). 443 non-slow tests pass at 93.65% coverage; ruff/format/mypy/lint-imports all green. `torch>=2.5.0` (CPU build) is now a top-level Python dep; the import-linter contracts gained narrowly-scoped carve-outs per ADR-002 and one layered `ignore_imports` for `train_policy → infrastructure.policies._network`.

**Why it stopped here:** 5-008 is a HUMAN CHECKPOINT — the developer must run the smoke train + 200-game eval against random and sign off. The slow reproducibility test also needs `node` on PATH, which lives on the developer's machine. The non-human Phase 5 work is done.

## Blockers

- **REQ-003 (live thecrucible.online deployment)** — needs coordination with keyteki maintainers via Discord `#development`. Captured as Phase 9 task `9-001`. Not blocking phases 5-8.
- **5-008 sign-off + 5-007 reviewer agent + 5-007 slow test** — all require either the developer or a host with `node` on PATH; the bot agent cannot complete them.

## Recent Decisions

| Decision | Rationale | Date |
|---|---|---|
| Imitation learning from the heuristic for the Phase 5 training skeleton (REINFORCE + value loss against terminal reward) | A randomly-initialised neural net produces useless self-play data; we need a reliable warm-start signal that beats random within the 30-minute smoke budget. True on-policy training waits for Phase 6 with MCTS | 2026-05-06 |
| 2pp win-rate tolerance over 200 games as the REQ-008 acceptance band (ADR-008) | Wilson CI at 200 games is ≈ ±7pp, so 2pp sits well inside the noise floor — passing the gate is real signal. Bit-equality is mechanically infeasible (CUDA atomicAdd, BLAS thread reorders) | 2026-05-06 |
| `_network.py` is the home of `PolicyValueNet`; train_policy crosses the layer boundary into infrastructure | Keeps `neural_policy.py` thin and avoids duplicating the network module. Permitted via a single layered `ignore_imports` (no broader relaxation); aligned with ADR-002's named training-loop exception | 2026-05-06 |
| Action features for v1 are kept lightweight (kind, normalized card-vocab index, text hash, playable flag, location hash, payload size) | Phase 5 only needs forward-pass shape + grad flow; richer action encoding belongs to 5-002 / 6-001 once we know the MCTS interface | 2026-05-06 |
| `EvaluateBot` carries a per-state action blacklist that resets on state-hash change | Without it, deterministic policies (heuristic) loop forever on engine-rejected `playable: True` actions; first 200-game eval ran for 19 minutes and recorded all draws | 2026-05-05 |
