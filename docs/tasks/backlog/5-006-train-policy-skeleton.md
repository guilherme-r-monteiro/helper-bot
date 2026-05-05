---
id: 5-006
title: TrainPolicy use case — skeleton (single worker, no MCTS)
status: backlog
phase: 5
prd-ref: REQ-004, REQ-009
created: 2026-05-05
updated: 2026-05-05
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

- [ ] `helperbot train --config configs/train.smoke.yaml --seed 0` completes within 30 minutes on CPU (smoke scale)
- [ ] Final checkpoint beats random in ≥ 60% of 50 games (looser than REQ-012; smoke-level proof of life)
- [ ] Run directory is fully populated: config copy, git-commit file, seed file, metrics JSONL, final summary

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure/test_train_smoke.py -v -m slow
```

Expected: passes within 30 minutes.

## Notes
