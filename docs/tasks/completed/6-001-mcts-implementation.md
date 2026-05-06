---
id: 6-001
title: MCTS implementation — PUCT search with replay-aware expand contract
status: backlog
phase: 6
prd-ref: REQ-004
created: 2026-05-05
updated: 2026-05-06
---

## Objective

PUCT-based Monte Carlo Tree Search: tree of game states, expand using policy priors, backup leaf values; standard AlphaZero-style. Pure Python (numpy) with explicit `Node` / `Edge` types — readable, testable, debuggable.

The 6-000 spike committed Path A as an action-replay implementation of the snapshot/restore RPC. Restore cost is **O(actions_from_root)**, not O(1). This task must therefore design the MCTS expand contract to amortize replay cost; a naive "snapshot at root, restore for every leaf" loop will not hit the throughput PRD target. The amortization strategy is part of the deliverable, not a follow-up.

## Context

### Read (required before starting)

- `docs/decisions/004-continuous-interleaved-selfplay.md`
- `docs/decisions/009-search-time-game-model.md`
- `docs/tasks/completed/6-000-snapshot-restore-spike.md` — Notes section: amortization paths in priority order
- `docs/architecture/README.md#search-time-game-model`
- `node/src/bridge/snapshot.js`, `node/src/bridge/in-process-engine.js` — the snapshot blob schema and restore-cost behaviour
- `python/src/helperbot/infrastructure/adapters/headless_engine.py` — the `snapshot(handle)` / `restore(blob, *, new_handle=None)` Python entry points
- AlphaZero pseudocode reference: <https://arxiv.org/abs/1712.01815>

### Write (every file that will change)

- `python/src/helperbot/infrastructure/policies/mcts/__init__.py`
- `python/src/helperbot/infrastructure/policies/mcts/_node.py` — `Node` with edges, prior, visit count, total value, terminal flag, **and the snapshot blob (or path-from-root) cached per node** so siblings share replay work
- `python/src/helperbot/infrastructure/policies/mcts/_search.py` — `run_simulations(root, n, prior_fn, value_fn, expand_fn) -> visit_distribution`
- `python/src/helperbot/infrastructure/policies/mcts/_expand.py` — concrete `expand_fn` factory that wraps `IGameEngine.snapshot/restore`; implements the chosen amortization strategy (see Notes)
- `python/tests/unit/infrastructure/policies/mcts/test_search.py` — toy tree where best move is known; assert MCTS converges to it given enough simulations
- `python/tests/unit/infrastructure/policies/mcts/test_expand_amortization.py` — counts the number of `restore` calls per N simulations against a stub engine adapter, asserts the chosen strategy stays within the budget defined below

### Depends on

- 5-001
- **6-000 (completed):** Path A committed as action-replay snapshot/restore. The expand contract below is binding.

## Acceptance Criteria

- [ ] `c_puct` exploration constant is configurable
- [ ] On a toy 2-action tree, MCTS converges to the optimal action with ≥ 100 simulations
- [ ] No PyTorch import inside the MCTS module — it consumes prior/value as injected callables
- [ ] **Replay-cost budget**: for N simulations from a single root with branching factor b, the total number of `engine.restore` calls is ≤ `2 * N` (i.e. no worse than two restores per simulation amortized — well below the naive `N * depth` bound). The test `test_expand_amortization.py` enforces this with a stub engine that increments a counter.
- [ ] The `expand_fn` interface accepts a parent `Node`, an action, and a "child snapshot blob or None" — never an action-from-root sequence — so callers can choose between snapshot-cached-at-node and path-replay strategies without changing the search loop
- [ ] One of the amortization strategies from 6-000's Notes is implemented and labeled in code (`STRATEGY = "tree-reuse-with-cached-snapshots"` or similar string constant); the other strategies are documented as alternatives in this task's Notes

## Verification

```bash
cd python && uv run pytest tests/unit/infrastructure/policies/mcts/ -v
```

Expected: all tests pass, including `test_expand_amortization.py` confirming the ≤ 2N restore-call budget on N=100 simulations.

```bash
cd python && uv run lint-imports
```

Expected: hexagonal layers contract still kept; the new `mcts/` module sits inside `infrastructure.policies` and only depends on `domain` + `application.ports`.

## Notes

Per ADR-009, the MCTS module is venue-neutral and policy-neutral: it consumes `prior_fn`, `value_fn`, and `expand_fn` as callables. The choice of self-play (perfect-info) vs play-time (determinized) MCTS is made by the caller injecting different `expand_fn` implementations — perfect-info expand calls `engine.snapshot/restore` directly; determinized expand samples a hidden-state realization first and then snapshots/restores. No PyTorch import in this module.

### Amortization strategy (default: tree-reuse with cached snapshots at nodes)

The 6-000 spike concluded with a restore cost of O(actions_from_root). The four amortization paths (in the priority order from 6-000's Notes) are:

1. **Tree reuse across moves** — keep the search tree rooted at the actually-played action; only replay diff between subtree root and child nodes.
2. **Snapshot caching at the root and at frequently-revisited nodes** — take one `engine.snapshot` per real move plus one snapshot per node that crosses a visit-count threshold; siblings under that node restore from the cached blob (cost = O(depth_below_cache), not O(depth_from_root)).
3. **NN-heavy / sim-light** — favor higher-quality leaf evaluations over deep simulation counts so sim count is not the multiplier on replay cost.
4. **Batched evaluations** — defer NN forward passes across siblings of a node to amortize Python↔Node IPC fixed overhead.

This task implements **(1) + (2)** as the default `expand_fn` (`STRATEGY = "tree-reuse-with-cached-snapshots"`). (3) is a tuning knob exercised in 6-005 / 6-007. (4) is deferred to 6-006 if profiling shows IPC dominates.

Concretely: each `Node` carries an optional `snapshot_blob: bytes | None`. The root always has one. A child node caches its own blob the first time it is visited from `expand_fn`; subsequent simulations through that node restore from the cached blob (one restore + one applyAction) rather than from the root (one restore + N applyActions). For N=100 simulations on a tree with branching factor b ≈ 30, this keeps total restores ≤ 2N (one per child creation + a few for selection-path replays in pathological cases). The `test_expand_amortization.py` test pins this with a stub engine.
