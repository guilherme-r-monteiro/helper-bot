---
id: 2-005
title: RandomPolicy — uniform-random action selection
status: backlog
phase: 2
prd-ref: REQ-005, REQ-012
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Ship the `RandomPolicy` infrastructure-layer implementation of the `Policy` protocol. RandomPolicy is the eval-baseline anchor for REQ-012 (≥95% win rate) and the smoke-test partner during early training.

## Context

### Read (required before starting)

- `python/src/helperbot/domain/policy.py` (from 2-002)
- `python/src/helperbot/domain/action.py` (from 2-001)

### Write (every file that will change)

- `python/src/helperbot/infrastructure/policies/random_policy.py` — `RandomPolicy` class taking a `numpy.random.Generator` for reproducibility; `select_action` uniformly samples from `legal_actions`
- `python/tests/unit/infrastructure/policies/test_random_policy.py` — same seed → same actions; different seeds → different actions (probabilistically); empty legal_actions raises (this is a bug condition, not graceful)

### Depends on

- 2-002

## Acceptance Criteria

- [ ] Two RandomPolicy instances with the same seed and same legal_actions return identical actions
- [ ] Empty legal_actions raises `IllegalActionError` (the engine should never present this; defensive)
- [ ] No PyTorch import; numpy only

## Verification

```bash
cd python && uv run pytest tests/unit/infrastructure/policies/test_random_policy.py -v
```

Expected: all tests pass.

## Notes
