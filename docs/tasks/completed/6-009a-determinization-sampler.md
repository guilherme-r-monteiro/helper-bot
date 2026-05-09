---
id: 6-009a
title: Determinization sampler — pure-Python observation-consistent sampling
status: completed
phase: 6
prd-ref: REQ-004, REQ-021
created: 2026-05-09
updated: 2026-05-09
---

## Objective

Implement the pure-Python sampler primitive that, given per-player constraints (deck pair,
zone sizes, known cards per zone), produces an observation-consistent
`DeterminizedState` — a plausible assignment of every unseen card to a hidden zone.
This is the foundation for `PlayTimeMctsPolicy` (6-009c); ensemble MCTS will draw `K`
samples and average visit counts. Sampler is fully decoupled from the engine (no
torch, no Node bridge calls) so it can be unit-tested deterministically.

## Context

### Read (required before starting)

- `docs/decisions/009-search-time-game-model.md` — perfect-info vs determinized boundary
- `python/src/helperbot/domain/policy.py` — `Policy` protocol the consumer (6-009c) implements
- `python/src/helperbot/domain/encoding/observation.py` — observation schema

### Write (every file that will change)

- `python/src/helperbot/infrastructure/policies/_determinization.py` — sampler module
- `python/tests/unit/infrastructure/policies/test_determinization.py` — unit tests

### Depends on

- None (self-contained primitive).

## Acceptance Criteria

- [x] Given a `PlayerConstraints` with deck = N cards and known cards across zones,
      `sample_determinization` produces a `DeterminizedState` whose multiset of cards
      across all zones equals the deck multiset exactly.
- [x] No card the bot has marked as known-in-zone-X is assigned to a different zone.
- [x] Same seed → same sample (determinism). Different seeds → different samples.
- [x] Duplicates in the deck (multiple copies of the same card id) are handled by
      multiset semantics; multiplicity-violating constraints raise
      `DeterminizationConsistencyError`.
- [x] No torch import inside `_determinization.py`.
- [x] Distribution coverage: across 50 different seeds, every card in the unseen pool
      lands in the hand at least once (sanity check on shuffle quality).

## Verification

```bash
cd python && uv run pytest tests/unit/infrastructure/policies/test_determinization.py -v --no-cov
```

Expected: 17 / 17 passing.

```bash
cd python && uv run pytest tests/unit -q --no-cov
```

Expected: full unit suite green (439 / 439).

```bash
cd python && uv run lint-imports
```

Expected: contracts kept (no PyTorch in sampler).

## Notes

Final structure:

- `ZoneConstraint(size, known_cards)` — one zone's constraint.
- `PlayerConstraints(deck_card_ids, hand, deck, discard, archives, in_play, purged)` —
  full per-player constraint set.
- `DeterminizedState(players: tuple[DeterminizedZones, ...])` — sampler output.
- `sample_determinization(constraints, rng)` — deterministic sampler.
- `constraints_from_zone_sizes(...)` — convenience builder; infers deck size when not
  specified, validates consistency.
- `make_seeded_rng(seed)` — `random.Random` factory for reproducibility.

The sampler shuffles the unseen pool with the rng, then fills zones in a fixed order
(`hand → archives → discard → purged → in_play → deck`). Filling order is
deterministic so that two calls with identical seeds produce identical assignments
even when total unknown count is split across multiple zones.
