---
id: 5-002
title: NeuralPolicy — Policy implementation wrapping PolicyValueNet
status: backlog
phase: 5
prd-ref: REQ-004
created: 2026-05-05
updated: 2026-05-05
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

- [ ] `select_action` is deterministic given a fixed network and input
- [ ] No gradient is computed during inference (verified by `assert_grads_off` test helper)
- [ ] Device-agnostic: same code path runs on CPU and CUDA

## Verification

```bash
cd python && uv run pytest tests/unit/infrastructure/policies/test_neural_policy.py -v
```

Expected: tests pass.

## Notes
