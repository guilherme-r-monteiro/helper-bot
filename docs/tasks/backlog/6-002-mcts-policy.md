---
id: 6-002
title: MctsPolicy — wraps NeuralPolicy with MCTS lookahead
status: backlog
phase: 6
prd-ref: REQ-004
created: 2026-05-05
updated: 2026-05-06
---

## Objective

`MctsPolicy` implements `Policy.select_action` by wrapping a `NeuralPolicy` (prior + value) with MCTS lookahead. Returns the chosen action AND the visit distribution (the MCTS-derived target for self-play training).

Engine state branching is provided by the `snapshot` / `restore` RPC delivered in 6-000 (Path A, action-replay implementation). Per 6-001's amortization contract, this policy must take a root snapshot once per real move and cache subtree snapshots inside the MCTS tree — never re-snapshot per simulation.

## Context

### Read (required before starting)

- `python/src/helperbot/domain/policy.py` (from 2-002)
- `python/src/helperbot/infrastructure/policies/neural_policy.py` (from 5-002)
- `python/src/helperbot/infrastructure/policies/mcts/_search.py` (from 6-001)

### Write (every file that will change)

- `python/src/helperbot/infrastructure/policies/mcts_policy.py` — `MctsPolicy(net, simulations, c_puct, engine: HeadlessEngineAdapter)`; constructs the perfect-info `expand_fn` from 6-001 by binding it to `engine.snapshot` / `engine.restore`; takes one root snapshot per `select_action` call and caches subtree snapshots in the MCTS tree per the 6-001 amortization contract
- `python/tests/integration/infrastructure/policies/test_mcts_policy.py` — vs random over 50 games; assert MCTS+net beats raw net (lookahead helps); record per-decision latency at 100 / 400 / 800 simulations

### Depends on

- 6-000, 6-001, 5-002, 1-005

## Acceptance Criteria

- [ ] `select_action` returns both action and `MctsVisits`
- [ ] MCTS+net beats raw net by a measurable margin in head-to-head over 50 games
- [ ] `simulations` parameter controls per-decision cost; documented latency at 100 / 400 / 800 simulations

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure/policies/test_mcts_policy.py -v -m slow
```

Expected: passes.

## Notes

Per ADR-009, this task implements the **self-play (perfect-info) variant** of `MctsPolicy`. The play-time (determinized) variant is `6-009-determinization-sampler.md` plus a separate `MctsPolicy` constructor that accepts an `IDeterminizedEngineAccess` port instead of an `IPerfectInfoEngineAccess` port. The two variants must not be importable from each other's package.

The 6-000 spike concluded with Path A as an action-replay implementation; restore cost is O(actions_from_root). The 6-001 expand contract handles amortization (tree reuse + cached subtree snapshots) so this task does not need to re-derive the strategy. The latency numbers recorded in the test (100 / 400 / 800 simulations) are the input to 6-005 / 6-007 strength-tier tuning.
