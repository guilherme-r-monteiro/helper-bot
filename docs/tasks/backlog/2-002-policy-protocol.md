---
id: 2-002
title: Policy protocol in domain layer
status: backlog
phase: 2
prd-ref: REQ-004, REQ-015
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Define the `Policy` protocol — the abstraction every action-selection strategy implements (random, heuristic, neural, MCTS-wrapped). The interface lives in domain because it expresses *what* the system needs from a policy without committing to *how* it's implemented.

## Context

### Read (required before starting)

- `docs/architecture/README.md#domain-layer`
- `python/src/helperbot/domain/action.py` (from 2-001)
- `python/src/helperbot/domain/state.py` (from 2-001)

### Write (every file that will change)

- `python/src/helperbot/domain/policy.py` — `Policy` `Protocol` with `select_action(observation, legal_actions, *, simulations=None) -> tuple[Action, MctsVisits | None]`; `MctsVisits` dataclass (`Mapping[int, int]` from action-index to visit count)
- `python/tests/unit/domain/test_policy.py` — verify Protocol is `@runtime_checkable`; verify a stub class with the right shape passes `isinstance` check; verify a stub missing the method fails

### Depends on

- 2-001

## Acceptance Criteria

- [ ] `Policy` is `@runtime_checkable` and has exactly one method
- [ ] The `simulations` parameter is keyword-only (forces explicit intent at call sites)
- [ ] `MctsVisits` is `frozen=True`
- [ ] Domain coverage stays at 100%

## Verification

```bash
cd python && uv run pytest tests/unit/domain/test_policy.py -v && uv run lint-imports
```

Expected: tests pass; lint-imports exit 0.

## Notes
