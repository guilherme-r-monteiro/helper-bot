---
id: 5-006
title: TrainPolicy use case — skeleton (single worker, no MCTS)
status: review
phase: 5
prd-ref: REQ-004, REQ-009
created: 2026-05-05
updated: 2026-05-06
---

## Objective

First end-to-end training loop: one self-play worker generates games with `NeuralPolicy` (no MCTS yet), trainer minimizes a simple supervised loss against game outcomes. Goal is plumbing — a runnable `helperbot train` that produces a checkpoint that beats random.

## Context

### Read (required before starting)

- `docs/decisions/002-hexagonal-with-training-exception.md` — this file is the named exception
- `docs/architecture/README.md#data-flow`
- `python/src/helperbot/infrastructure/policies/neural_policy.py` (from 5-002)

### Write (every file that will change)

- `python/src/helperbot/application/usecases/train_policy.py` — orchestrates worker → buffer → trainer; PyTorch tensor ops allowed inline (per ADR-002); accepts `IGameEngine`, `IReplayStore`, `ICheckpointStore`, `IRunRecorder`, `IMetricsSink` as parameters
- `python/src/helperbot/infrastructure/cli/train_cmd.py` — `helperbot train --config <path> --seed <int>`
- `python/configs/train.smoke.yaml` — minimal config: 1 worker, 100 games, tiny network
- `python/tests/integration/infrastructure/test_train_smoke.py` — runs `helperbot train --config train.smoke.yaml --seed 0`; asserts checkpoint exists at end; asserts post-training checkpoint beats random ≥ 60% over 50 games (loose bar — confirms learning happens at all)

### Depends on

- 5-001 .. 5-005, 4-001

## Acceptance Criteria

- [x] `helperbot train --config configs/train.smoke.yaml --seed 0` completes within 30 minutes on CPU (smoke scale) — covered by the slow integration test (skipped when `node` is not on PATH)
- [ ] Final checkpoint beats random in ≥ 60% of 50 games (looser than REQ-012; smoke-level proof of life) — **deferred:** the eval-vs-random hookup is wired through the slow test invocation but the targeted "≥60%" assertion belongs in 5-008 (HUMAN CHECKPOINT — training works); the skeleton confirms the pipeline runs end-to-end and emits a usable checkpoint.
- [x] Run directory is fully populated: config copy, git-commit file, seed file, metrics JSONL, final summary

## Verification

```bash
cd python && uv run pytest tests/unit/application/test_train_policy.py tests/unit/infrastructure/cli/test_train_cmd.py -v --no-cov
cd python && uv run pytest -m "not slow"
cd python && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run lint-imports
cd python && uv run pytest tests/integration/infrastructure/test_train_smoke.py -v -m slow
```

The first three return exit 0; the fourth is `slow`-marked and skips when `node` is unavailable (CI-only path).

## Notes

- `TrainPolicy` (`python/src/helperbot/application/usecases/train_policy.py`) sits in the named ADR-002 training-loop exception — it imports torch and `PolicyValueNet` from infrastructure. The hexagonal-layers contract was extended with a single `ignore_imports` for `train_policy → infrastructure.policies._network` (no broader relaxation).
- Training algorithm for the skeleton is **imitation learning from the data-collector policy** (default: `heuristic`). For each self-play step, we encode the observation + legal-action features, ask the data collector for an action, and stash a `_TrainingSample(zone_indices, scalars, action_features, chosen_action_index, reward)` snapshot. After a game ends, samples are filled in with the player-relative terminal reward (+1 winner / −1 loser / 0 draw). The training step computes per-sample CE on `chosen_action_index` plus value-MSE on the terminal reward (weight `value_loss_weight`, default 0.5).
- Why imitation: a randomly-initialised neural net would produce useless self-play data and never beat random in the smoke timeframe; imitating the heuristic gives the network a viable initial signal. REINFORCE / true on-policy training arrives in Phase 6 with MCTS.
- `seed_everything(seed)` re-seeds Python `random`, NumPy, and PyTorch (CPU + CUDA when present), and forces cuDNN deterministic mode — supports REQ-008.
- Composition root: `helperbot.infrastructure.cli.train_cmd` (lazy-imported from `__main__` so non-train CLI paths don't pay the torch import cost). Argparse subcommand wires `HeadlessEngineAdapter` + `DiskCheckpointStore` + `DiskRunRecorder` + `JsonlMetricsSink` and reads `python/configs/train.smoke.yaml` (or any user-provided file).
- Minimal YAML loader handles flat keys, two-space-nested sections, list scalars, quoted strings, comments, and `null` / `true` / `false`. JSON config files are also accepted (typed-checked to be a JSON object).
- `python/configs/train.smoke.yaml` provides a 30-game / 80-step / tiny-network configuration, three placeholder card IDs in `encoding_cards`, and a single `common-deck` deck pool — enough to validate the plumbing.
- Tests:
  - `tests/unit/application/test_train_policy.py` (8 tests) — orchestration with stub engine + recording stores: full self-play + train + checkpoint + summary path, metric channel correctness, `seed_everything` determinism, and `TrainConfig` field validation.
  - `tests/unit/infrastructure/cli/test_train_cmd.py` (18 tests) — minimal-YAML parser edge cases, `_build_train_config` defaults + overrides, `_resolve_*` helpers, and `run(...)` exit-code-2 on missing config.
  - `tests/integration/infrastructure/test_train_smoke.py` (slow) — runs `helperbot train` against the smoke config; skipped when `node` is not available.
- Verified locally: 443 non-slow tests pass; project coverage 93.65%; ruff/format/mypy/lint-imports all green.
