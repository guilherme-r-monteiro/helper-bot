# ADR 012: Determinization scrubber as pure permutation of existing card instances

**Status**: Accepted
**Date**: 2026-05-09
**Deciders**: Guilherme Monteiro

## Context

6-009b needed a scrubber that takes a true blob snapshot (from 6-002b) plus a
sampled `DeterminizedState` (from 6-009a) and produces a new blob whose
opponent-hidden zones (hand, deck) match the determinization. Visible state
(in_play, discard, archives, public scalars, current pipeline) must be preserved
byte-for-byte.

The blob format encodes Card instances with a class-specific prototype
(`Tendril`, `Loot`, etc.) plus an instance state including pre-built
`abilities` populated at deck-prep time by `setupAbilities()`. Naively, installing
a sample looked like it required either:

1. Rebuilding cards from card data (call `Deck.createCard` per slot, run
   `setupAbilities`, splice into the blob graph). This re-invokes the full
   ability-construction path that 6-002b had to wrestle with, and the
   closure-rebind / re-event-registration scaffolding that landed there is the
   single most fragile part of the snapshot stack.
2. Swapping the `cardId` field on existing instances and patching the prototype
   so the engine's class lookup is correct after restore. This still leaves
   ability state stale (the abilities tree was built for the *old* cardId).

Both options reopen the closure barrier that 6-002b mostly closed. Both also
risk blowing the 30 ms p99 budget — the rebuild path is several milliseconds per
card before any IPC overhead.

## Decision

The scrubber installs a sample by **permuting the existing Card-Instance refs
across each player's hand+deck slots**, mutating only the per-card `location`
field. No re-classing. No ability rebuild. No instance reallocation.

This is justified by the following invariant: for any snapshot `B` of a
specific game, the multiset of card-ids in `player.hand ∪ player.deck` is
fully determined by what the player has *not yet seen* — and the sampler's
`unseen_pool` is exactly that multiset. Therefore any consistent
`DeterminizedState` is a permutation of the same card-ids the blob already
contains across those two zones. A pure permutation suffices to install it.

Pre-conditions enforced by `scrubBlob`:
- Each player's `det.hand.length === blob.player.hand.length`.
- Each player's `det.deck.length === blob.player.deck.length`.
- Multiset of `det.hand ∪ det.deck` equals multiset of card-ids in
  `blob.player.hand ∪ blob.player.deck`.

If any pre-condition fails, `scrubBlob` throws `DeterminizationScrubError`.
The Python sampler's consistency contract (see `_determinization.py`)
guarantees these hold for samples derived from `extract_observed_facts(blob)`.

## Rationale

- **Correctness:** every Card instance after scrub keeps its original class,
  uuid, owner, abilities tree, and event registrations. The only mutation is
  `card.location` ('hand' ↔ 'deck'), which the engine sets routinely during
  normal play and which downstream code already tolerates.
- **Simplicity:** no interaction with the closure / ability-rebuild paths.
  6-002b's path B is preserved as the only place those concerns live.
- **Performance:** measured ~1 ms p99 at depth 60 against a 30 ms budget
  (`blob-determinization.test.js`). End-to-end through IPC measured ~25 ms p99
  against a 100 ms budget (`test_blob_scrub.py`).

## Consequences

### Positive
- Zero risk of regressing the closure barrier; the scrubber doesn't touch
  `card.abilities`, `setupAbilities`, or event registration.
- Trivially deterministic: the same blob + same determinization always produces
  the same scrubbed blob (modulo deep-clone identity).
- Cheap enough to run on every MCTS expansion if desired.

### Negative
- Cannot install a sample that has card-ids outside the blob's hidden pool.
  This is fine *by construction* of the determinization sampler, but it means
  the scrubber cannot be repurposed to inject arbitrary cards (e.g. for a
  what-if analysis or a "shuffle in a fresh card" feature) — a future caller
  with that need would have to take the full-rebuild path.
- The scrubber's hidden-zone scope is currently `{hand, deck}`. If the policy
  later wants to determinize archives or purged (e.g. for a card whose archives
  are face-down), this ADR has to be revisited.

### Neutral
- Visible zones (in_play, discard, archives, purged) are untouched. The
  scrubber assumes the determinization for those zones equals reality, which
  holds for samples drawn from `extract_observed_facts`.

## Alternatives Considered

| Alternative | Pros | Cons | Why Rejected |
|---|---|---|---|
| Restore → mutate live game → re-snapshot | Maximum fidelity; reuses engine's own card factory | Restore + snapshot is 30–50 ms; blows the latency budget. Reopens 6-002b's closure-barrier path. | Too slow; too risky |
| Reallocate card instances inside the blob (new Card-Instance nodes per slot, re-class via `cardData[id]` lookup) | Class fidelity for opponent's freshly-drawn cards | Requires re-running `setupAbilities()` at restore time on freshly-allocated cards; depends on the closure rebind path; latency unclear | Re-introduces the exact hazard 6-002b just closed |
| Swap `cardId` and `className` on existing instances; let restore re-create abilities | One-pass mutation; cheap | The instance's pre-built `abilities` tree is now stale (built for the old class). Either we re-run setupAbilities (back to alternative #2's risk) or accept stale abilities (correctness-broken on play). | Either expensive or wrong |

## Implementation

- [x] `node/src/bridge/blob-determinization.js` — `scrubBlob(blob, det)` and `extractObservedFacts(blob)`.
- [x] `node/src/bridge/messages.js` — `SCRUB_SNAPSHOT` command + `SNAPSHOT_SCRUBBED` event.
- [x] `node/src/bridge/engine-bridge.js` — `handleScrubSnapshot` dispatch.
- [x] `python/src/helperbot/infrastructure/policies/_determinization_bridge.py` — `extract_observed_facts` (Python port), `constraints_from_observed_facts`, `determinization_to_wire`.
- [x] `python/src/helperbot/infrastructure/adapters/headless_engine.py` — `scrub_snapshot`.
- [x] Unit + slow integration tests across both languages.

## Success Metrics

- [x] Identity scrub preserves visible-state hash (verified via integration round-trip).
- [x] Permuted scrub installs prescribed cardIds at prescribed positions.
- [x] 25-action no-throw budget after scrub+restore.
- [x] `scrubBlob` p99 < 30 ms; `scrub_snapshot` p99 < 100 ms incl. IPC.

## Review Date

Revisit if 6-009c/d benchmarks reveal that the permutation-only scope is
materially worse than a full-rebuild scrubber for MCTS strength. Revisit also
if a future feature requires injecting card-ids outside the blob's hidden pool
(at which point the alternative-2 path would need to be designed and gated).
