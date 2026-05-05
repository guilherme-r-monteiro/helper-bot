# ADR 006: Single persistent Node subprocess per worker, recycled every N games

**Status**: Accepted
**Date**: 2026-05-05
**Deciders**: Guilherme, AI pair-programming partner

## Context

The Node engine bridge takes hundreds of milliseconds to start (Node + keyteki module load + card-data load). Self-play training plays thousands of games per training run. Spawning a fresh Node process per game would dominate wall-clock. On the other hand, long-running Node processes accumulate memory drift (engine state, GC pressure, possible card-implementation leaks) — eventually they slow or crash.

## Decision

Each Python self-play worker owns one Node subprocess and reuses it across many games. The subprocess starts a fresh `Game` (one `new Game(...)` call) per game request, but the Node process itself persists. After every N games (configurable; default N=200), the worker recycles its subprocess: kills the old one, spawns a fresh one, re-loads card data. Recycle is non-blocking — the worker just starts the next game on the new subprocess.

## Rationale

- Avoids the dominant per-game startup cost.
- Bounds memory drift to N games' worth of accumulated state.
- N is configurable per run for tuning; aggressive recycle (low N) for stress tests, lazy recycle (high N) for steady-state training.
- Recycle is observable: the metrics sink emits `worker.subprocess_recycled` events; if recycle frequency spikes (e.g. due to crashes), it shows up in monitoring.

## Consequences

### Positive
- 1-2 orders of magnitude faster per-game wall-clock vs spawn-per-game.
- Memory stays bounded over runs that span days.
- Crash recovery: if the subprocess dies mid-game, the worker logs the failure, marks that game as `internal-error`, and recycles immediately (fold into normal recycle code path).

### Negative
- **State bleed risk** between games inside the same subprocess. Mitigation: each game's `Game` instance is fully constructed fresh; the subprocess holds only card data and module state, not game state. Verified in tests: a game-1 `Game` object is never referenced by game-2 code.
- **Memory leaks in keyteki cards** could shorten the effective recycle interval. Mitigation: monitor `process.memoryUsage()` heap before/after each game; if growth exceeds threshold, recycle early.

### Neutral
- The recycle interval is a tunable knob. Reasonable defaults documented in `configs/train.yaml`.

## Alternatives Considered

| Alternative | Pros | Cons | Why Rejected |
|---|---|---|---|
| Spawn fresh Node per game | Maximum isolation; trivially correct | Per-game startup dominates; ~10× slower training | Not viable for self-play scale |
| Long-lived subprocess, no recycling | Simplest code | Memory drift; crashes after long runs; debug nightmare | Doesn't scale to multi-day runs |
| Worker-pool of Node processes shared across Python workers | Better resource sharing on heavy hardware | Complex IPC routing; head-of-line blocking on slow games | Premature optimization for our hardware budget |
| Embed keyteki in a Node-side worker thread pool | Avoids cross-process IPC | keyteki is not designed for thread-safety; would need careful audit | Not worth the audit cost when stdio works |

## Implementation

- [ ] `python/src/helperbot/infrastructure/adapters/headless_engine.py` owns subprocess lifecycle; tracks game count per subprocess; recycles at threshold
- [ ] `node/src/bridge/engine-bridge.js` resets card-cache per game start; emits `engine.memory_after_game` heartbeat
- [ ] Test: kill subprocess mid-game; verify Python worker emits `internal-error` outcome and recovers on next game
- [ ] Test: 500-game smoke run with default N=200 — observe exactly 2 recycles, all games complete

## Success Metrics

- Mean per-game wall-clock < 5× the wall-clock of "engine-only logic time" (excluding inference) — i.e. Node bridge overhead does not dominate.
- Zero orphaned Node processes after CI runs.
- Per-run unrecycled-subprocess crash rate < 1%.

## Review Date

Revisit if (a) memory drift becomes a documented training stability issue, (b) we add a worker-pool topology, or (c) keyteki ships a "fresh game in same process" optimization.
