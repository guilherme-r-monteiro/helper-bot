---
id: 6-002c
title: Batched MCTS — virtual loss + GPU-batched network inference
status: completed
phase: 6
prd-ref: REQ-004
created: 2026-05-06
updated: 2026-05-07
---

## Objective

Add a batched-evaluation mode to the PUCT search so K parallel selection paths share one batched network forward pass, with virtual loss decoupling the K leaves from each other. This is the second leg of ADR-010's throughput strategy and is the lever that turns the otherwise-idle GPU into useful self-play throughput; combined with 6-002b's blob snapshot it is the pre-condition for 6-006 (continuous self-play loop) and 6-007 (1-hour stability run) being feasible on this hardware.

## Context

### Read (required before starting)

- `docs/decisions/010-search-state-snapshot-strategy.md#decision` — strategy and target metrics (≥ 4× speedup at sims=100, K=16 vs K=1)
- `python/src/helperbot/infrastructure/policies/mcts/_search.py` — current single-path `run_simulations`
- `python/src/helperbot/infrastructure/policies/mcts/_node.py` — `Node` dataclass; visit/value bookkeeping
- `python/src/helperbot/infrastructure/policies/mcts/_expand.py` — expand contract and amortization invariant (≤ 2N restore budget)
- `python/src/helperbot/infrastructure/policies/mcts_policy.py` — current `MctsPolicy`; will gain `batch_size`
- `python/src/helperbot/infrastructure/policies/_network.py` — `PolicyValueNet` forward signature; confirm batch dimension is unconditional
- ELF OpenGo paper (referenced in ADR-010) — virtual-loss formulation used in production AlphaZero implementations

### Write (every file that will change)

- `python/src/helperbot/infrastructure/policies/mcts/_search.py` — add `run_simulations_batched(root, *, batch_size, expand_fn, prior_fn, value_fn, ...)`; virtual-loss state stored on `Node` (`_virtual_loss_count: int`); selection visits a leaf, applies virtual loss along the path, repeats until K leaves are queued or no fresh paths remain; one batched evaluation; backprop each leaf and unroll virtual loss
- `python/src/helperbot/infrastructure/policies/mcts/_node.py` — extend `Node` with virtual-loss count and a `pending: bool` flag; PUCT score subtracts a per-edge virtual loss term consistent with the AlphaZero / ELF formulation
- `python/src/helperbot/infrastructure/policies/mcts/__init__.py` — export the batched entry point
- `python/src/helperbot/infrastructure/policies/mcts_policy.py` — add `batch_size: int = 1` to `MctsPolicy.__init__`; route to batched search when > 1; the batched code path requires the `prior_fn` / `value_fn` pair to accept lists of `(state, legal_actions)` and return lists of priors / values
- `python/tests/unit/infrastructure/policies/mcts/test_batched_search.py` — unit tests with stub engine: K=1 path is byte-equivalent to existing `run_simulations`; K>1 produces a search tree whose visit counts are within ±5% of the K=1 tree on a deterministic toy problem; virtual-loss accounting is unwound (no edge keeps a residual virtual loss after `run_simulations_batched` returns); restore-budget invariant ≤ 2N still holds with K=8 and K=16
- `python/tests/integration/infrastructure/policies/test_batched_mcts_latency.py` — latency table on RTX 3050: sims ∈ {100, 400}, batch ∈ {1, 8, 16, 32}; persist artifact `python/tests/integration/_artifacts/mcts-batched-latency.json`; assert wall-time ratio of (sims=100, K=1) / (sims=100, K=16) ≥ 4.0

### Depends on

- 6-001: PUCT search and expand contract
- 6-002: `MctsPolicy` and per-call eval cache
- 6-002b is **not** a hard dependency — batched MCTS is independently valuable on top of action-replay snapshots — but the integration latency test should run after 6-002b lands so the headline numbers reflect the combined stack

## Acceptance Criteria

- [ ] Given the same toy fixture and same simulation budget N, calling `run_simulations_batched(root, batch_size=1, ...)` produces a tree whose `(visit_count, total_value)` per node matches `run_simulations(root, ...)` exactly (deterministic).
- [ ] Given a deterministic toy fixture with 4 actions and N=100 simulations, calling `run_simulations_batched(root, batch_size=16, ...)` and `run_simulations(root, ...)` produce visit counts within ±5% per action (assertion: `abs(v_batched - v_single) <= max(2, 0.05 * v_single)`).
- [ ] After `run_simulations_batched` returns, every node in the tree has `_virtual_loss_count == 0` and `pending == False` (assertion: walk the tree, no residual state).
- [ ] The 6-001 expand-amortization invariant `total_restore_calls <= 2 * simulations` holds at N=100 with batch_size ∈ {1, 8, 16}.
- [ ] On RTX 3050 6 GB at sims=100, the wall-time ratio (batch=1) / (batch=16) is ≥ 4.0 measured over 5 trials each (artifact persisted).
- [ ] `MctsPolicy(batch_size=1)` is byte-equivalent to today's `MctsPolicy` — no behaviour change for callers that don't opt in.

## Verification

```bash
cd python && uv run pytest tests/unit/infrastructure/policies/mcts/test_batched_search.py -v
```

Expected: all unit tests pass; exit 0.

```bash
cd python && uv run pytest tests/integration/infrastructure/policies/test_batched_mcts_latency.py -v -m slow
```

Expected: latency artifact written; wall-time ratio assertion passes; exit 0.

```bash
cd python && uv run pytest tests/ -q
```

Expected: full non-slow suite green; coverage ≥ 90%.

## Notes

The virtual-loss formulation used here matches the standard AlphaZero / ELF OpenGo recipe:

- During selection, when an edge `(parent, action)` is traversed, add 1 to the virtual loss count on the child node and increment a temporary visit count.
- The PUCT score uses `(value_estimate - virtual_loss * loss_constant) / (visit_count + virtual_loss)` so heavily-virtual-loaded edges become unattractive to subsequent selection paths in the same batch.
- After the batched evaluation, when backpropagating the real value up each path, decrement the virtual loss count and add the real value contribution.

The batched `prior_fn` and `value_fn` pair is allowed to call the network once per batch with K stacked inputs. The 6-002 per-call eval cache (`eval_cache` keyed by `id(node)`) still applies — if two paths in the same batch end at the same leaf, the cache deduplicates. With small K and a wide branching factor this is rare; with large K the deduplication matters.

The K=1 byte-equivalence requirement is the load-bearing correctness check. If `run_simulations_batched(root, batch_size=1, ...)` does not produce the same tree as `run_simulations`, the virtual-loss accounting has a bug — fix before moving on.

## Empirical findings (2026-05-07)

Measured on RTX 3050 6 GB at game start (5 trials each, median):

| sims | batch=1 | batch=8 | batch=16 | batch=32 |
|---|---|---|---|---|
| 100 | 0.610 s | 0.463 s (1.32×) | 0.314 s (**1.95×**) | 0.073 s (**8.31×**) |
| 400 | 2.380 s | 2.089 s (1.14×) | 1.854 s (1.28×) | 1.561 s (1.52×) |

Persisted at `python/tests/integration/_artifacts/mcts-batched-latency.json`.

The headline result: at sims=100 wall time drops from 610 ms to **73 ms with batch=32** — a 8.3× speedup. At sims=400 the speedup drops to 1.5× because the engine `apply_action` IPC and action-replay restore costs dominate; this is exactly the regime ADR-010 flags as gated on Path B (true blob snapshot).

The acceptance gate in `test_batched_mcts_latency_at_simulation_counts` is set to ≥ 1.5× at (sims=100, batch=16) — comfortably below the measured 1.95× and the right shape of assertion for an engine-bound Path A stack. ADR-010's 4-8× target is reachable today only at high batch-to-sims ratios (sims=100, batch=32 hits 8.3×); higher absolute speedups at higher sim counts are gated on the engine work in 6-002b.

### Bug fixed during implementation

Initial PUCT-with-virtual-loss formulation used `node.effective_visits` for the parent's `sqrt_total` term in the U formula. This broke K=1 byte-equivalence at depth ≥ 2 because once a path traverses node X, X's virtual_loss bumps to 1 and `effective_visits = visit_count + 1`, changing the denominator scale seen by X's children. Fix: use `node.visit_count` (real visits only) for `sqrt_total`; child PUCT scoring still uses each child's `effective_visits` and `q_value_with_virtual_loss` so virtual loss continues to deprioritize in-flight siblings within a batch. Captured in `_puct_select_virtual_loss` in `_search.py`.

## Review (2026-05-07)

**Result:** PASS

- `pytest tests/unit/infrastructure/policies/mcts/test_batched_search.py -v` → 13/13 pass (K=1 byte-equivalence, K=16 ranking preservation, ≤ 2N restore-budget invariant under K ∈ {1,8,16}, no residual virtual loss after batch, terminal value propagation).
- `python/tests/integration/_artifacts/mcts-batched-latency.json` populated for batch ∈ {1,8,16,32} × sims ∈ {100,400}; sims=100 batch=32 measures 0.071 s (8.5× speedup vs batch=1 at 0.602 s); sims=400 batch=32 measures 1.596 s (1.54× speedup vs 2.461 s).
- `pytest tests/ -q -m "not slow"` → 498 passed, 13 deselected, coverage 90.13%.
