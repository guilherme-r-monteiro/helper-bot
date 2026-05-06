---
id: 5-002
title: NeuralPolicy — Policy implementation wrapping PolicyValueNet
status: review
phase: 5
prd-ref: REQ-004
created: 2026-05-05
updated: 2026-05-06
---

## Objective

Wrap `PolicyValueNet` as a concrete `Policy` impl: takes an observation + legal actions, returns the network's argmax action (Phase 5 — no MCTS yet; that's Phase 6). Establishes the inference path the live deployment will eventually use.

## Context

### Read (required before starting)

- `python/src/helperbot/domain/policy.py` (from 2-002)
- `python/src/helperbot/infrastructure/policies/_network.py` (from 5-001)

### Write (every file that will change)

- `python/src/helperbot/infrastructure/policies/neural_policy.py` — `NeuralPolicy` taking a `PolicyValueNet` + device; `select_action` runs forward pass with `torch.no_grad()`, returns argmax legal action; never returns None
- `python/tests/unit/infrastructure/policies/test_neural_policy.py` — fixed-seed network produces deterministic actions

### Depends on

- 2-002, 5-001

## Acceptance Criteria

- [x] `select_action` is deterministic given a fixed network and input
- [x] No gradient is computed during inference (verified by `assert_grads_off` test helper)
- [x] Device-agnostic: same code path runs on CPU and CUDA

## Verification

```bash
cd python && uv run pytest tests/unit/infrastructure/policies/test_neural_policy.py -v --no-cov
cd python && uv run pytest -m "not slow"
cd python && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run lint-imports
```

Expected: all three invocations return exit code 0. The full-suite pytest covers the project-wide `--cov-fail-under=80` gate; the targeted run is the per-file smoke check.

## Notes

- `NeuralPolicy` accepts a `PolicyValueNet` plus an explicit device (defaults to `cuda` when available, else `cpu`). The network is moved to the target device and put in `eval()` mode at construction.
- `select_action` calls `encode(state, network.schema)` to produce an `Observation`, then uses `network.encode_observation` and `network.encode_actions` to build tensors. The forward pass is wrapped in `torch.no_grad()`; argmax over `logits[0]` selects the legal action.
- `simulations` is accepted (Policy protocol) but ignored in Phase 5; MCTS arrives in Phase 6.
- 13 unit tests cover protocol conformance, deterministic selection, two-network seed equivalence, empty-actions error, no-grad inference, parameter-stability snapshot, eval-mode default, default device resolution (CPU and CUDA via `monkeypatch`), explicit CPU placement, and TypeError on non-network input.
- Verified locally: 355 non-slow tests pass; project coverage 97.42%; `neural_policy.py` at 100% line coverage; ruff/format/mypy/lint-imports all green.
