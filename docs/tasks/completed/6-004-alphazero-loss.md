---
id: 6-004
title: AlphaZero training loss — cross-entropy(visits) + MSE(value)
status: completed
phase: 6
prd-ref: REQ-004
created: 2026-05-05
updated: 2026-05-07
---

## Objective

Replace the Phase 5 supervised loss with the canonical AlphaZero loss: policy = cross-entropy of network output against MCTS visit distribution; value = MSE of network output against episode terminal reward; plus L2 regularization.

## Context

### Read (required before starting)

- `python/src/helperbot/application/usecases/train_policy.py` (from 5-006)
- `docs/decisions/005-pure-terminal-reward.md`

### Write (every file that will change)

- `python/src/helperbot/application/usecases/train_policy.py` — replace loss function; weight policy and value losses (configurable; default both 1.0)
- `python/configs/train.alphazero.yaml` — config for AlphaZero-style runs (more workers, more sims)
- `python/tests/integration/infrastructure/test_alphazero_loss.py` — toy fixture; assert loss decreases over a few training steps when given correlated targets

### Depends on

- 5-006, 6-002, 6-003

## Acceptance Criteria

- [ ] Loss has three named components: `policy_loss`, `value_loss`, `l2_loss`; logged separately
- [ ] On a toy fixture, all three components decrease over 100 training steps
- [ ] Loss formula is documented in a docstring on the loss function (the one place comments are allowed: explaining a non-obvious math invariant)

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure/test_alphazero_loss.py -v
```

Expected: passes.

## Notes

## Implementation (2026-05-07)

- `python/src/helperbot/application/usecases/train_policy.py`:
  - New `LossComponents` dataclass (total, policy, value, l2) and a public `alphazero_loss(...)` function with a docstring spelling out the formula (per task acceptance #3 and the user-confirmed exception to the no-docstrings rule).
  - `_train_one_step` now returns `LossComponents` instead of a single float; backward pass is on `total`.
  - Soft target derivation: `_soft_target(sample, n_actions)` returns `visit_i / total_visits` when `mcts_visits` is present, else a one-hot at `chosen_action_index` (preserves smoke-config behavior; mathematically equivalent to the prior NLL on those samples).
  - L2 term computed explicitly (`sum_theta theta**2`) rather than relying on AdamW's `weight_decay`, so the metric is logged independently.
  - `TrainConfig` gains `policy_loss_weight=1.0`, `l2_loss_weight=1e-4`; default `value_loss_weight` raised from 0.5 to 1.0 to match the AlphaZero recipe.
  - `execute()` emits all three components per step on the trainer.step channel.
- `python/src/helperbot/infrastructure/cli/train_cmd.py`: `_build_train_config` reads the new weight knobs from yaml.
- `python/configs/train.alphazero.yaml`: new recipe (400 self-play games, 4000 train steps, batch=256, l2=1e-4, hidden=192/trunk=256/3 layers).
- `python/tests/integration/infrastructure/test_alphazero_loss.py`:
  - `test_alphazero_loss_components_decrease_with_mcts_visits` runs 100 AdamW steps on a tiny correlated batch (4 samples × 3 actions, target visits 30:1:1) and asserts mean(last 10) < mean(first 10) for policy, value, and l2 each. L2 weight bumped to 1e-2 in the toy fixture so the L2 term has visible teeth in 100 steps.
  - `test_alphazero_loss_uses_one_hot_fallback_when_visits_missing`: builds samples with `mcts_visits=None`, confirms the loss still computes finite components (the one-hot fallback path).
  - `test_alphazero_loss_components_match_total`: weighted sum of components matches `LossComponents.total`.

The 6-004 scope intentionally stops here. CLI wiring of `MctsPolicy` as a `data_collector` (so `train.alphazero.yaml` can actually be invoked end-to-end) is deferred — the user confirmed loss-only scope; that plumbing belongs to 6-005 or a 6-004b follow-up.

## Review (2026-05-07)

**Result:** PASS

- `pytest tests/integration/infrastructure/test_alphazero_loss.py -v` → 3/3 pass.
- `pytest tests/ -q -m "not slow"` → 503 passed (500 + 3 new), 13 deselected, coverage 90.24%.
- mypy + ruff clean on `train_policy.py`, `train_cmd.py`, and the new integration test.
