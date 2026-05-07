# ADR 010: Search-state snapshot strategy revisited — true blob snapshot + batched MCTS

**Status**: Accepted
**Date**: 2026-05-06
**Deciders**: Guilherme, AI pair-programming partner

## Context

ADR-009 committed Phase 6 to PUCT MCTS over a `snapshot(handle) -> blob` / `restore(blob) -> handle` RPC on the engine bridge. The 6-000 spike landed Path A as an **action-replay implementation**: the blob carries `(seed, decks, actions)` and `restore` re-runs every action through the JS engine. 6-001 amortized the worst case with `tree-reuse-with-cached-snapshots`, pinning per-search restore work at ≤ 2N for N simulations.

6-002 produced the first end-to-end measurement of this stack on hardware:

| Configuration | Wall time |
|---|---|
| Latency at game start, 100 sims, RTX 3050 | 0.96 s |
| Latency at game start, 800 sims, RTX 3050 | 6.26 s |
| Per-MCTS-move at action 25 (sims=32) | ~0.25 s |
| Per-MCTS-move at action 500 (sims=32) | ~0.5 s |
| 50-game head-to-head (sims=16, partial run) | ~170 s/game avg, two of six games hit MAX_ACTIONS=1500 |

Two deficiencies surfaced:

1. **Throughput is engine-bound, not GPU-bound.** The network forward pass on RTX 3050 is sub-millisecond; the dominant cost per simulation is `apply_action` IPC (~1-3 ms) plus, for newly-materialized leaves, action replay from root (O(actions_from_root)). The 6-001 cache absorbs much of the worst case but does not change the asymptote and does not increase GPU utilization.
2. **Per-game wall time of 20-30 minutes makes serious AlphaZero-style self-play training infeasible on this hardware.** A naive recipe of 1000 games per training stage would take weeks of continuous GPU. Scaling to a 20 GB Ada workstation only buys parallelism (more workers per GPU) — it does not reduce per-game latency.

This ADR resolves the throughput question before Phase 6 commits to bulk training.

## Decision

Adopt a two-part throughput strategy under the same `snapshot/restore` RPC contract from ADR-009:

1. **True blob snapshot (replaces action-replay implementation, same RPC contract).** A new `snapshot(handle) -> blob` implementation serializes the full keyteki `Game` instance state into a self-describing JSON-style blob. `restore(blob) -> handle` reconstructs an equivalent `Game` instance by allocating the class graph and rehydrating instance fields, re-attaching card abilities and behavioural functions by class identity rather than by replay. Restore cost becomes O(state size), independent of action history depth.

2. **Batched MCTS with virtual loss and batched network inference.** `MctsPolicy.select_action` runs K parallel selection paths through the search tree using virtual-loss decoupling, batches the resulting K leaf evaluations into one network forward pass, and reconciles backpropagation. K is configurable (target K=16 on RTX 3050, K=32-64 on Ada 20 GB).

The two changes are independent and multiplicative. Both apply to self-play training (perfect-info MCTS) and to the determinized play-time mode (ADR-009). Neither changes the public `Policy` protocol.

The current action-replay implementation remains the fallback path — it stays in the codebase under a feature flag until the true-blob path passes byte-equivalence and self-play stability gates.

## Rationale

The action-replay implementation was the right choice for 6-000's feasibility-spike timeline: it sidestepped the open question of whether keyteki `Game` instances are serializable at all, and it gave us a working snapshot/restore RPC in a single week. The cost was always understood to be O(actions_from_root); 6-001 was the agreed amortization layer.

The 6-002 measurement shows that even with full amortization the throughput is too low for AlphaZero-style training. The asymptotic argument was directionally right but the cache absorbs more than expected at shallow root depths; the realistic per-game speedup from a true blob snapshot in isolation is ~3-8×, not the 50-300× the depth-only model suggests.

Batched MCTS is the larger and more reliable win on its own (~4-8× from GPU utilization alone, well-established in the AlphaZero literature) and is multiplicative with the true-blob snapshot. The combined target gain is **15-65× per game** on RTX 3050, and **180-2000 games/hour** on Ada 20 GB.

The serialization concern that drove Path A in 6-000 is real but bounded: keyteki `Game` instances do contain functions (card abilities, triggered effects, prompts) but these functions live on the prototype chain and on card definitions imported at module load time, not on instance fields. A custom serializer that stores only instance state and tags each object with its constructor name can rehydrate the class graph by looking up constructors at restore time. This is the same shape as MongoDB's BSON, IPython's pickle dispatch, and GraphQL's normalized cache — well-understood territory, not novel research.

## Consequences

### Positive

- Per-game self-play wall time on RTX 3050 drops from ~20-30 min to a projected ~30 s - 2 min, opening multi-day soak runs to hours.
- GPU utilization rises from near-idle to a useful fraction of the network's theoretical throughput; the existing CUDA budget on this hardware becomes meaningful.
- The same code path serves training (perfect-info MCTS) and play (determinized MCTS); no fork in the implementation.
- Path A action-replay remains available as a correctness oracle: round-trip equivalence (state hash after `restore(snapshot(g))` matches `g`) tested across both paths during the migration.

### Negative

- The custom serializer is non-trivial: card abilities, prompt callbacks, triggered effects, and event-bus subscriptions all need a deterministic story. The risk is silent state divergence — a missed instance field that happens not to matter for early-game positions but corrupts late-game search.
- Batched MCTS adds a significant control-flow change: virtual loss bookkeeping, K-way selection coordination, GPU-batched evaluation. The reference implementations in the literature are well-documented but require careful integration with the 6-001 expand contract.
- Migration period: two paths coexist. Test surface doubles temporarily.

### Neutral

- The RPC contract is unchanged; downstream consumers (`MctsPolicy`, `make_replay_expand_fn`, future determinized variant) see no API delta.
- `tree-reuse-with-cached-snapshots` from 6-001 remains correct under both implementations; its cache becomes lighter under the true-blob path because individual blobs are larger but materialization is single-step rather than multi-step.

## Alternatives Considered

| Alternative | Pros | Cons | Why Rejected |
|---|---|---|---|
| Stay on action-replay; rely on tree reuse + strength tiering to manage cost | Zero new architecture; ships fastest. | Per-game cost stays at 20-30 min; bulk training requires weeks of continuous GPU; project schedule slips. | Insufficient for Phase 6's bulk-training tasks (6-006, 6-007). |
| Process-fork-based snapshot via Linux `fork()` copy-on-write | True O(1) snapshot via the kernel; no serializer code needed. | Each fork holds full Node memory (hundreds of MB); fan-out across an MCTS tree is multiplicative; no production-tested AlphaZero pattern. | Memory cost makes parallel workers infeasible; engineering risk on subprocess coordination. |
| In-process Node via N-API + shared memory | Eliminates IPC entirely; `apply_action` from ~3 ms to ~0.1 ms. | 3-6 weeks of build engineering; introduces native build dependency on Python install; stability concerns under V8 isolate management. | High effort, multiplicative gain only on top of the chosen options. Defer as a future optimization. |
| Native port of keyteki rules to Rust or Python | O(memcpy) state, no IPC, thousands of sims/sec. | 3-6 months; thousands of cards each with custom logic; high risk of subtle rule divergence from upstream keyteki. | Schedule incompatible with Phase 6; revisit if the project commits to long-lived self-play training. |
| MuZero-style learned dynamics | Removes engine from the inner search loop entirely; theoretical ceiling is GPU-only. | Multi-month research project; learned model accuracy degrades off-distribution; brittle for evaluation against a real opponent. | Research scope, not engineering scope. Defer indefinitely. |
| Reduce sims at deep states (strength-tier curve) only | Already planned in 6-005; zero new architecture. | Modest 2-4× gain; does not unlock the regime where MCTS strength dominates. | Necessary but not sufficient; complementary to this ADR rather than an alternative. |

## Implementation

- [ ] **6-002 amendment** — drop the random-weight head-to-head strength assertion; keep wiring smoke + latency capture (already done; rationale: random-weight 50-game H2H is statistically noisy and engine-bound; real strength evidence belongs in 6-005 vs a trained baseline).
- [ ] **6-002b — true blob snapshot** — `node/src/bridge/snapshot.js` gains a `buildBlobSnapshot(game)` / `restoreFromBlob(blob)` pair; `engine-bridge.js` exposes them as `snapshot_blob` / `restore_blob` RPC methods behind a `--snapshot-mode={replay,blob}` flag; round-trip equivalence test against the action-replay path on a 200-action fixture.
- [ ] **6-002c — batched MCTS** — `helperbot.infrastructure.policies.mcts._search` gains a `run_simulations_batched(root, *, batch_size, ...)` entry point with virtual loss and batched evaluation; `MctsPolicy` defaults to batched mode; latency table updated for K = 1, 8, 16, 32.
- [ ] **6-003a — Phase 5 supervised warm-start checkpoint** — re-run Phase 5's GPU PPO recipe; persist the checkpoint to `runs/warm-start/checkpoint.pt`; smoke 88% vs random reproduces.
- [ ] **6-003 onwards** — bootstrap from the warm-start checkpoint; flip self-play workers to `snapshot-mode=blob` and `batched=true` once gates pass.

## Success Metrics

- True blob snapshot: byte-equivalent state after `restore(snapshot(g))` for 100% of round-trip fixtures across actions {1, 25, 100, 250, 500}; restore wall time under 50 ms p99 at all depths on RTX 3050.
- Batched MCTS: ≥ 4× wall-time speedup at sims = 100, batch = 16 vs sims = 100, batch = 1 on the same hardware.
- Combined: a single 50-game head-to-head against the heuristic policy completes in under 30 minutes on RTX 3050 (vs ~14 hours projected at current Path A throughput).

## Review Date

2026-06-15 — re-evaluate after 6-002b, 6-002c, and the first 6-007 stability run. If the combined gain is below 15× per game, escalate to in-process Node (alternative #3 above) before committing to long soak runs.
