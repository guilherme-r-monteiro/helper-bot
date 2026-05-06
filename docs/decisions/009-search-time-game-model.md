# ADR 009: Search-time game model — perfect-info self-play, determinized play-time, strength as a runtime knob

**Status**: Accepted
**Date**: 2026-05-06
**Deciders**: Guilherme, AI pair-programming partner

## Context

The architecture (`docs/architecture/README.md`) and the Phase 6 backlog assume PUCT MCTS in the AlphaZero lineage but never resolve four load-bearing questions:

1. **State branching.** AlphaZero assumes the search can cheaply clone the game state. ADR-006 commits us to a single persistent Node subprocess per worker that holds the keyteki `Game` in-process. The bridge has no `snapshot` / `restore` RPC, and keyteki was not designed to be serialized.
2. **Stochasticity.** KeyForge has random card draws and several abilities with random outcomes. AlphaZero's deterministic-transition assumption does not hold.
3. **Imperfect information.** The opponent's hand and deck order are hidden. AlphaZero's perfect-information assumption does not hold.
4. **Live play.** The thecrucible.online server (REQ-003) owns the canonical game state in live mode. We cannot snapshot a remote game; if MCTS is to run live, it must run against a local mirror.

Separately, the project goal has been clarified: HelperBot should be **challenging across multiple levels of play, including experienced players, with strength configurable at runtime**. A pure policy network trained from heuristic imitation cannot deliver an `expert` tier — search is the load-bearing technique that produces the upper end of the strength range.

This ADR resolves all four questions in one decision so Phase 6 / 7 / 8 / 9 backlogs can be planned coherently.

## Decision

HelperBot adopts a **two-mode search-time game model**:

- **Training time (self-play episode generation):** PUCT MCTS expands nodes against a Python-controlled local Node subprocess via a new `snapshot(handle) -> blob` / `restore(blob) -> handle` RPC on the engine bridge. Self-play episodes use **perfect-information** state during search (we own both seats; there is no opponent to deceive). The deployed policy network is distilled from this perfect-info-search-improved data.
- **Play time (any mode where a human is the opponent — local-lobby and live):** PUCT MCTS runs against a local **mirror** of the game state, expanding only over **determinizations** of hidden information (sampled plausible opponent hands and deck orders consistent with what has been observed). Determinizations are ensembled — N independent searches over N samples, visit counts averaged. **The bot never sees information that a human in its seat could not see.**

A **strength configuration** is exposed at runtime mapping a single `strength` parameter to MCTS simulation count, action-selection temperature, optional ε-noise, and choice of underlying policy (random / heuristic / network / network+MCTS). The configuration is uniform across local-lobby and live; only the operational parameters (per-move time budget) differ.

Phase 6 begins with a **time-boxed feasibility spike (≤ 1 week)** validating that the keyteki `Game` object can be serialized and restored in practice. If the spike succeeds, the rest of Phase 6 proceeds against the snapshot/restore RPC (Path A). If the spike turns up unbounded problems (e.g. card definitions riddled with closures over engine-global state), we fall back to a subprocess-pool-with-action-replay approach (Path B); only if both fail do we revisit the project scope.

## Rationale

- **Bounds the project's biggest unknown to one week.** The spike resolves "does this approach work at all?" before any of 6-001 through 6-008 are implemented. Failure modes are observable and recoverable.
- **Engineering risk, not research risk.** Snapshot/restore is a well-understood serialization problem; determinized MCTS is a well-understood imperfect-info adaptation (used by bridge and poker bots). MuZero would have introduced research risk — failure modes that are slow to detect and hard to localize. Rejected.
- **Strength configurability is a near-free byproduct.** MCTS simulation count is the most expressive single strength knob in the literature; the policy protocol (`select_action(..., *, simulations=None)`) was already designed to carry it. No protocol change.
- **Honesty about what the bot can see.** The two-mode framing makes the cheating boundary explicit: training-time search may use perfect information because there is no human to deceive; play-time search may not, ever. ADRs and code review can both enforce this.
- **Live play parity.** The mirror-engine pattern lets `expert` and `max` tiers exist on thecrucible.online subject only to time-control limits. No artificial cap; users get the same UX local and live.
- **Preserves Phase 5 work.** The `Policy` protocol, `Episode` / `MctsVisits` types, replay buffer, checkpoint store, run recorder, and metrics sink all remain unchanged. `NeuralPolicy` continues to back the `casual` and `intermediate` strength tiers.

## Consequences

### Positive

- Phase 6 has a clear gate (the spike) instead of an open-ended "implement MCTS" task.
- Strength tiers are a v1 feature, not a future expansion. The bot is usable as a beginner's training partner from day one (low strength) and as a serious opponent at the top end.
- The cheating boundary is encoded in the architecture, not just in an aspirational comment. `MctsPolicy` constructed for self-play accepts a different state-access port than `MctsPolicy` constructed for play-time inference.
- Live-side MCTS shares 90% of its implementation with training-side MCTS — only the state-access adapter differs (mirror vs. direct). One algorithm, two adapters.

### Negative

- **Spike risk.** ≤ 1 week of Phase 6 is exploratory. If the spike turns up unbounded keyteki problems, fallback to Path B brings throughput risk.
- **Determinization weakens search at equal compute.** Play-time MCTS at N simulations is somewhat weaker than perfect-info MCTS at N simulations because branches are spent on hidden-state samples. Mitigation: ensemble across multiple determinizations; budget more sims for high strength tiers.
- **Mirror-engine sync is real complexity.** Phase 9 grows by a real task (mirror init, action sync, hidden-info sampling, divergence detection). Not free.
- **Phase 7 (ONNX export bundle) grows.** The deployable artifact is no longer just an ONNX model — it includes Node-side MCTS code and a determinization sampler. Bundle versioning and release-cut tasks are larger.
- **Spike has a real keyteki authoring requirement.** Adding `snapshot` / `restore` to the bridge involves modifying `node/src/bridge/engine-bridge.js` and possibly thin shim code over keyteki internals. This is the boundary closest to keyteki source we will get.

### Neutral

- ADR-004 (continuous interleaved self-play) is unchanged in principle but its tuning (workers per trainer, sims per move) is sensitive to the spike outcome.
- The `Policy` protocol's `simulations` parameter, which was always present, becomes load-bearing instead of decorative.
- `EvaluateBot` (REQ-010, Phase 4) gains a strength parameter for benchmarking strength tiers against fixed opponents; no protocol break.

## Alternatives Considered

| Alternative | Pros | Cons | Why Rejected |
|---|---|---|---|
| **Path B — subprocess pool with action replay from root, no snapshot RPC** | No keyteki modifications; works with stdio JSONL as-is | Replay cost is O(actions-from-root); KeyForge turns are long; likely fails the PRD throughput target of ≥ 5 episodes/min at meaningful sim counts | Held in reserve as Path A's fallback only |
| **Path C — MuZero / learned dynamics** | No engine in the search loop at all; naturally handles stochasticity and imperfect info; cleanest deployment path | Research risk: dynamics-model collapse, recurrent-unroll instability, Reanalyse compute cost; thin prior art on stochastic imperfect-info card games on consumer GPUs; failure modes are slow to detect | Risk profile incompatible with the "lower-risk" project posture |
| **Path D — policy network only, no MCTS at v1** | Simplest possible; reuses Phase 5 infrastructure entirely | Caps strength at "slightly better than the heuristic"; cannot deliver an `expert` strength tier; conflicts with the goal of being challenging to experienced players | Insufficient for the stated product goal |
| **Cap strength tiers at `intermediate` for live play (policy-only live, full range local)** | Avoids mirror-engine work in Phase 9 | Splits UX across venues; users on the public ladder get a strictly weaker bot for no algorithmic reason; hides a defensible choice as a limitation | Mirror engine is bounded engineering; not worth the UX cost |
| **Allow perfect-info peeking during play-time search ("cheating MCTS")** | Strongest possible bot at any compute budget; no determinization complexity | This is cheating against a human. Non-negotiable | Not a candidate |

## Implementation

- [x] Phase 6 — `6-000-snapshot-restore-spike.md`: time-boxed (≤ 1 week) spike to add `snapshot` / `restore` RPC to the engine bridge; success criterion is round-trip equivalence on a 30-turn game. **Outcome (2026-05-06):** Path A committed as an action-replay implementation of the snapshot/restore RPC. True deep-clone of `Game` is infeasible (`v8.serialize` rejects functions; keyteki has no native deserialize). Action-replay achieves byte-equivalent restore by also patching `crypto.randomUUID` to a deterministic Math.random-based variant at bridge load time. Restore cost is O(actions_from_root); 6-001 must amortize via tree reuse and/or root-only snapshots. See task Notes for the full breakdown.
- [ ] Phase 6 — `6-001` through `6-008` rewritten: prepend "depends on 6-000 success" to every task; specify Path A by default with Path B fallback addressed in `6-001`'s Notes
- [ ] Phase 6 — new task `6-009-determinization-sampler.md`: hidden-info sampling for play-time MCTS (consistent with observation history)
- [ ] Phase 7 — `7-001-export-inference-bundle.md` extended: bundle now includes Node-side MCTS code, determinization sampler, and version manifest covering both
- [ ] Phase 7 — new task `7-007-node-mcts-runner.md`: JS implementation of PUCT search, mirroring the Python implementation, callable from the live and local-lobby bridges
- [ ] Phase 8 — new task `8-005-strength-config-cli.md`: `strength` parameter exposed via CLI and config; mapping to internal knobs documented
- [ ] Phase 9 — new task `9-002a-mirror-engine-init-and-sync.md`: local mirror lifecycle, action-sync, observed-outcome reconciliation, divergence detection
- [ ] `docs/architecture/README.md`: live data-flow paragraph rewritten to reflect mirror-engine + Node-side MCTS; new "Search-Time Game Model" subsection summarizing this ADR
- [ ] `docs/prd/full-prd.md`: REQ-004 acceptance gains a reference to this ADR; new REQ-021 (strength configuration)
- [ ] `docs/decisions/004-continuous-interleaved-selfplay.md`: review note added — tuning depends on spike outcome
- [ ] `docs/decisions/index.md`: row for ADR-009

## Success Metrics

- **Spike outcome (≤ 1 week):** Either snapshot/restore round-trips a 30-turn game cleanly (commit to Path A) or fallback to Path B is invoked with a documented failure list.
- **Play-time non-cheating audit:** A test exists that constructs a game state, asks `MctsPolicy` (play-time variant) for an action, and asserts the policy never reads opponent-hidden fields from the observation it was given.
- **Strength tier separation:** In a fixed-deck round-robin, each adjacent strength tier wins ≥ 60% over the tier below it across 200 games.
- **Live-vs-local strength parity:** At equal `strength` and equal time budget, win rate against the heuristic differs by ≤ 5pp between local-lobby and live (via mirror engine sync).

## Review Date

Revisit if: (a) the spike fails and we commit to Path B, requiring a follow-up ADR documenting the throughput compromises; (b) the determinization-ensemble compute cost exceeds the live time budget at the target strength tier, forcing a strength cap on live; (c) future research on stochastic imperfect-info MuZero matures enough that revisiting Path C becomes attractive (purely informational — no v1 trigger).
