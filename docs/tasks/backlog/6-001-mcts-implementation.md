---
id: 6-001
title: MCTS implementation — PUCT search
status: backlog
phase: 6
prd-ref: REQ-004
created: 2026-05-05
updated: 2026-05-05
---

## Objective

PUCT-based Monte Carlo Tree Search: tree of game states, expand using policy priors, backup leaf values; standard AlphaZero-style. Pure Python (numpy) with explicit `Node` / `Edge` types — readable, testable, debuggable.

## Context

### Read (required before starting)

- `docs/decisions/004-continuous-interleaved-selfplay.md`
- `docs/architecture/README.md#data-flow`
- AlphaZero pseudocode reference: <https://arxiv.org/abs/1712.01815>

### Write (every file that will change)

- `python/src/helperbot/infrastructure/policies/mcts/__init__.py`
- `python/src/helperbot/infrastructure/policies/mcts/_node.py` — `Node` with edges, prior, visit count, total value, terminal flag
- `python/src/helperbot/infrastructure/policies/mcts/_search.py` — `run_simulations(root, n, prior_fn, value_fn, expand_fn) -> visit_distribution`
- `python/tests/unit/infrastructure/policies/mcts/test_search.py` — toy tree where best move is known; assert MCTS converges to it given enough simulations

### Depends on

- 5-001

## Acceptance Criteria

- [ ] `c_puct` exploration constant is configurable
- [ ] On a toy 2-action tree, MCTS converges to the optimal action with ≥ 100 simulations
- [ ] No PyTorch import inside the MCTS module — it consumes prior/value as injected callables

## Verification

```bash
cd python && uv run pytest tests/unit/infrastructure/policies/mcts/ -v
```

Expected: tests pass.

## Notes
