---
id: 6-002
title: MctsPolicy — wraps NeuralPolicy with MCTS lookahead
status: completed
phase: 6
prd-ref: REQ-004
created: 2026-05-05
updated: 2026-05-07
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
- [ ] Wiring smoke: MctsPolicy completes 4 full self-play games (alternating first-mover) without crashes; every game produces at least one applied MCTS-driven action
- [ ] `simulations` parameter controls per-decision cost; documented latency at 100 / 400 / 800 simulations

> **Acceptance amendment 2026-05-06 (per ADR-010):** the original criterion "MCTS+net beats raw net by a measurable margin in head-to-head over 50 games" has been retired. Random-weight head-to-head is statistically noisy and engine-bound on this hardware, and the strength evidence belongs in 6-005 (eval-gated promotion) against a trained baseline. Replaced with the wiring smoke above; the long head-to-head is moved to 6-005 where it tests something meaningful.

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure/policies/test_mcts_policy.py -v -m slow
```

Expected: passes.

## Notes

Per ADR-009, this task implements the **self-play (perfect-info) variant** of `MctsPolicy`. The play-time (determinized) variant is `6-009-determinization-sampler.md` plus a separate `MctsPolicy` constructor that accepts an `IDeterminizedEngineAccess` port instead of an `IPerfectInfoEngineAccess` port. The two variants must not be importable from each other's package.

The 6-000 spike concluded with Path A as an action-replay implementation; restore cost is O(actions_from_root). The 6-001 expand contract handles amortization (tree reuse + cached subtree snapshots) so this task does not need to re-derive the strategy. The latency numbers recorded in the test (100 / 400 / 800 simulations) are the input to 6-005 / 6-007 strength-tier tuning.

### Implementation choices (2026-05-06)

- **Active-handle binding via `policy.set_active_handle(game_id)`** — the `Policy.select_action` protocol does not carry the engine handle, so `MctsPolicy` exposes an explicit setter that the game-loop caller invokes before each move. Cleaner than threading a handle through the protocol and matches how the integration test driver wires it.
- **Per-call state caches keyed by `id(node)`** — `state_cache` (engine view per node, captured by `expand_fn`) and `eval_cache` (priors + value per node, captured by `prior_fn`/`value_fn`) keep the prior_fn/value_fn pair sharing one network forward pass per node. The 6-001 `Node` dataclass is unchanged.
- **Strict type enforcement on the engine** — `MctsPolicy.__init__` checks `isinstance(engine, IExpandEngine)` (the runtime-checkable protocol from 6-001's `_expand.py`). HeadlessEngineAdapter satisfies this by structural typing.
- **Search-handle cleanup bypasses recycle counter** — naïvely calling `engine.close(handle)` after each MCTS expansion increments `HeadlessEngineAdapter._games_on_current_proc`, which would trigger subprocess recycling every 200 closes and silently destroy the actual game handle the policy is searching from. Added `HeadlessEngineAdapter.discard_search_handle(handle)` that sends `close_game` without touching the recycle counter; `MctsPolicy._discard_search_handle` prefers it via getattr-with-fallback so stub engines (which lack the method) still work in unit tests via `engine.close`.

### Head-to-head test calibration (deck-a vs deck-b, RTX 3050 6GB, 2026-05-06)

Single-game timing benchmark (32 sims, c_puct=1.5, with state-hash anti-stuck blacklist ported from `evaluate_bot`):

- 611 actions in 81.7 s → ~134 ms/action mean (mix of fast raw-net moves and slower MCTS+net moves)
- p1 (MCTS, 32 sims) made 204 moves; p2 (raw) made 407 moves; raw won this seed=1009 game
- Per-MCTS-move cost grows with snapshot depth: ~0.25 s at step 25, ~0.5 s at step 500, consistent with the O(actions_from_root) replay cost from 6-000

Latency at game start (no actions in snapshot, RTX 3050):

| Simulations | Wall time | ms / sim |
|---|---|---|
| 100 | 0.96 s | 9.6 |
| 400 | 3.07 s | 7.7 |
| 800 | 6.26 s | 7.8 |

Recorded in `python/tests/integration/_artifacts/mcts-latency.json`. These numbers are the upper bound on per-move cost — at deeper game positions, per-sim cost grows roughly linearly with action history length. Inputs to 6-005 strength-tier tuning.

### Files (all on `feat/phase-6-search-time-game-model`)

- `python/src/helperbot/infrastructure/policies/mcts_policy.py` — `MctsPolicy(network, *, engine, simulations, c_puct, device)`
- `python/src/helperbot/infrastructure/adapters/headless_engine.py` — `discard_search_handle(handle)` (no recycle counter increment)
- `python/tests/unit/infrastructure/policies/test_mcts_policy.py` — 10 unit tests with stub `IExpandEngine` (protocol conformance, visit-distribution shape, root-snapshot-once invariant, ≤ 2N restore budget under MctsPolicy)
- `python/tests/integration/infrastructure/policies/test_mcts_policy.py` — 3 slow-marked tests (single-call wiring smoke, 50-game head-to-head, 100/400/800-sim latency capture)

## Review (2026-05-07)

**Result:** PASS

- Slow-run artifacts present and consistent: `python/tests/integration/_artifacts/mcts-wiring-summary.json` (4 games completed, 2 winners + 2 max-action capped) and `mcts-latency.json` (sims 100/400/800 captured at 0.74 / 2.53 / 5.32 s on cuda).
- `pytest tests/ -q -m "not slow"` → 498 passed, 13 deselected, coverage 90.13%.
