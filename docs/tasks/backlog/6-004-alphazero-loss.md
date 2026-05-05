---
id: 6-004
title: AlphaZero training loss — cross-entropy(visits) + MSE(value)
status: backlog
phase: 6
prd-ref: REQ-004
created: 2026-05-05
updated: 2026-05-05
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
