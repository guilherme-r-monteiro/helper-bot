---
id: 6-009b
title: Blob determinization scrubber — install a sampled hidden state into a snapshot
status: backlog
phase: 6
prd-ref: REQ-004, REQ-021
created: 2026-05-09
updated: 2026-05-09
---

## Objective

Build a scrubber that takes a true blob snapshot (from 6-002b) and a `DeterminizedState`
(from 6-009a) and produces a NEW blob whose opponent-hidden zones (hand, deck order,
archives, purged) match the determinization sample exactly. The visible state (in_play,
discard counts, public scalars, current pipeline) is preserved byte-for-byte. This is the
load-bearing primitive for `PlayTimeMctsPolicy` (6-009c) — without scrubbing, the bot has
no way to feed a sampled hidden state into the existing engine for rollout.

## Context

### Read (required before starting)

- `docs/decisions/010-search-state-snapshot-strategy.md` — blob format
- `docs/decisions/009-search-time-game-model.md` — perfect-info vs determinized boundary
- `node/src/bridge/blob-snapshot.js` — blob node graph (see `__t__: 'Instance', className: 'Card'` nodes)
- `node/src/bridge/in-process-engine.js#_summarizeState` — visible-state contract
- `python/src/helperbot/infrastructure/policies/_determinization.py` — sampler API + `DeterminizedState`

### Write (every file that will change)

- `node/src/bridge/blob-determinization.js` — new module: `scrubBlob(blob, determinization, deckPair) -> blob` and helper `extractObservedFacts(blob) -> ObservedFacts` so the Python side can build constraints from a snapshot
- `node/test/unit/bridge/blob-determinization.test.js` — round-trip tests: scrub → restore → engine plays without throwing; observed-zone preservation; opponent-zone replacement
- `python/src/helperbot/infrastructure/policies/_determinization_bridge.py` — Python wrapper that calls the Node side via the engine bridge (or a new IPC frame)
- `node/src/bridge/engine-bridge.js` — add `scrub` command frame to apply a determinization to a snapshot
- `python/src/helperbot/infrastructure/adapters/headless_engine.py` — expose `scrub_snapshot(blob, determinization) -> blob` method
- `python/tests/integration/infrastructure/adapters/test_blob_scrub.py` — slow integration: full round-trip from real snapshot through scrubber

### Depends on

- 6-002b: true blob snapshot — scrubber operates on its blob format
- 6-009a: determinization sampler — provides the input

## Acceptance Criteria

- [ ] Given a snapshot `B` and a `DeterminizedState` consistent with `B`'s observed
      sizes, `scrubBlob(B, det)` returns a blob `B'` that restores into a game where:
      `state_hash` of in_play, discard sizes, public scalars, and current phase is
      identical to `B`'s; opponent's hand contents match `det.players[opponent].hand`
      multiset; opponent's deck top N matches `det.players[opponent].deck` for at least
      the next N draws.
- [ ] Given a scrubbed blob, applying any legal action does not throw a
      closure/key-not-found error within the next 25 actions.
- [ ] `scrubBlob` runs in < 30 ms p99 at depth 500 (one-pass walk over blob nodes).
- [ ] Python `HeadlessEngineAdapter.scrub_snapshot(blob, det)` round-trips end-to-end
      under 100 ms p99 (includes IPC).
- [ ] `extractObservedFacts(blob)` returns an `ObservedFacts` whose
      `constraints_from_zone_sizes` projection round-trips: feeding it back into the
      sampler with a fresh seed produces a `DeterminizedState` whose visible sizes match
      the original blob.

## Verification

```bash
cd node && npm test -- test/unit/bridge/blob-determinization.test.js
```

Expected: all unit tests pass; exit 0.

```bash
cd python && uv run pytest tests/integration/infrastructure/adapters/test_blob_scrub.py -v -m slow
```

Expected: integration round-trip passes; latency p99 < 100 ms recorded.

```bash
cd python && uv run pytest tests/unit -q --no-cov
```

Expected: full unit suite green.

## Notes

The scrubber must be careful about:

- **Card identity**: the blob holds Card instances with `uuid` (per-game) and `id`
  (card-pool). Replacing a hand card requires constructing a fresh Card instance
  (or finding one in the pool already in the deck) and patching all in-instance
  references. The simplest implementation may *swap card.id (and downstream derived
  fields)* on existing Card instances rather than reallocating — preserves identity
  in pipeline contexts.
- **`game._events` and TriggeredAbility registrations**: scrubbing must invalidate
  card abilities tied to the old card identity and re-register fresh ones for the
  new identity. Reuse the patterns from `_rebuildCardAbilities` in 6-002b.
- **Deck order**: opponent's deck is an array of Card refs in `game.players[N].deck`.
  Reorder + reidentify to match `det.players[opponent].deck`.

Implementation should reuse the closure-capture / ability-rebuild scaffolding already
in `blob-snapshot.js`. The scrubber is a transformation pass over an existing blob,
not a new serializer.
