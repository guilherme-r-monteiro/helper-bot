---
updated: 2026-05-09T11:56:00Z
mode: BUILD
phase: 6
---

## Current State

**Mode:** BUILD
**Active task:** 6-002b true-blob snapshot — closure rebinding + per-engine RNG landed; **14/16 node unit + 5/5 python integration tests passing**; remaining 2 unit + 5 parity-integration failures share a single architectural cause (plain-object closure capture for prompt handlers)
**Tasks in review:** none
**Phase:** 6 of 11 — MCTS + AlphaZero
**PRD status:** Approved (REQ-021 added 2026-05-06)
**Architecture status:** Approved (ADR-010 needs minor amendment — closure barrier confirmed but partially addressable)
**Branch tip:** `feat/phase-6-search-time-game-model` at `3484726` (work-in-progress; awaiting commit of this session)

## Resume Here

Read **`docs/tasks/active/6-002b-true-blob-snapshot.md`** — the new
"Implementation Notes (continuation 2026-05-09 08:00 UTC →)" section has the full progress log,
test result tables, and the next-session punch list (plain-object closure capture for prompt
handlers, then flip default `snapshot_mode` to `blob`).

Quick summary of this session's gains:

1. **Smarter ownership map** for `() => this.method()` closures — walks the realized graph to
   find an instance that has the method on its prototype and references the bearer. Fixes the
   `this.endPhase is not a function` crashes in cross-path follow-up tests.
2. **Card abilities re-instantiation** (Option A from the prior session's recommendation) —
   `_rebuildCardAbilities` resets `card.abilities` and re-runs `card.setupAbilities()` for
   cards with active CardEffects, then patches each CardEffect's `condition`/`match` with the
   freshly-constructed template's closures. Fixes the `card.hasKeyword(non-string)` crashes.
3. **Per-engine `Math.random`** with rng state captured in the blob — each game-entry now
   holds its own rng function; `applyAction` swaps `Math.random` for the duration. The blob
   carries `rngState` so blob-restored games inherit the correct rng state (which previously
   lived only in the engine's global). Fixes uuid-divergence between replay-restored and
   blob-restored games when both share the global rng.

Net test deltas: 13/16 → 14/16 unit; 4/5 → 5/5 python integration; wall-time benchmark still
green at 50 ms p99.

Quick pickup commands:

```bash
cd .
cat docs/tasks/active/6-002b-true-blob-snapshot.md   # see "Implementation Notes (continuation ...)"
cd node && npm test -- test/unit/bridge/blob-snapshot.test.js
cd python && uv run pytest tests/integration/infrastructure/adapters/test_blob_snapshot_*.py -v -m slow
```

## Last Session

**What was done (2026-05-09 morning):**

- Resumed from `3484726` (overnight pass complete with 13/16 + 4/5).
- Implemented Option A (card-abilities rebuild) and verified it fixes the
  `this.condition is not a function` failure mode.
- Identified a second root cause beyond the closure barrier: two engines were sharing the
  global `Math.random`, which advanced uuid generation differently between replay and blob
  paths. Rewrote `_seeded-random.js` to expose live `state` on its rng functions and added
  per-engine rng with `withSwappedRandom`. Captured `rngState` in the blob.
- Updated cross-path tests + parity tests to use `engine.snapshot(id, {mode: 'blob'})` and
  `engine.restore(blob, id)` rather than the bypass path that didn't carry rng state.
- Cleaned up scratch debug files; left no stale infrastructure.

**Why it stopped here:** the remaining 2+5 failures all stem from one architectural issue —
prompt-handler closures live on plain objects (`properties.handlers[]` on `HandlerMenuPrompt`),
and the snapshot walker does not currently capture closures inside plain objects. Capturing
them naively would require a heuristic to bind `this` to the *enclosing step* (e.g., the
`ActionWindow` that called `game.promptWithHandlerMenu`) rather than the prompt itself. The
prototype that captured plain-object closures was reverted because the binding heuristic
preferred the inner `HandlerMenuPrompt` (which has a `complete()` method) over the outer
`ActionWindow`. Needs a structural pointer (e.g., a `parentStep` field set at `queueStep`
time) to disambiguate.

## Blockers

- **Plain-object closure capture for prompt handlers** — full description in
  `docs/tasks/active/6-002b-true-blob-snapshot.md` § "Remaining work (next session)". The
  remaining 2 unit + 5 parity-integration failures all derive from this single gap.
- **REQ-003 (live thecrucible.online deployment)** — Phase 9 task `9-001`. Not blocking
  Phase 6.

## Recent Decisions

| Decision | Rationale | Date |
|---|---|---|
| Per-engine `Math.random` with state in blob | Two engines sharing global rng caused uuid divergence in cross-path follow-up tests; per-game rng + `withSwappedRandom` isolates them; `rngState` in blob lets blob-restored games inherit the correct rng state | 2026-05-09 |
| Option A: rebuild card abilities at restore | `card.setupAbilities()` regenerates the closures that `CardEffect.condition`/`match` need; freshly-constructed templates patch existing CardEffects; `_cardNeedsAbilityRebuild` skips cards with no active effects to keep p99 < 50 ms | 2026-05-09 |
| Smarter closure ownership via referrer index | Replaced `_buildPipelineOwnershipMap` with a generic referrer index that walks the realized graph for each `() => this.method()` closure and prefers a non-Game instance that has the method AND references the bearer; fixes SimpleStep `this.endPhase`/`this.startPhase` errors | 2026-05-09 |
| Closure barrier identified — ADR-010 Rationale needs amendment | keyteki stores closures as instance fields (CardEffect.condition, TriggeredAbility callbacks, etc.); ADR claim that "functions live on the prototype chain... not on instance fields" is partially incorrect; substantial re-instantiation work required | 2026-05-09 |
| InProcessEngine.startGame now calls patchGlobalMathRandom internally | Source and replay-restored games used different RNG states (only bridge command path patched); now both consistent | 2026-05-09 |
| _expandDeckCards falls back to entry.card.id | Deck.prepare() mutates `data.cards = data.cards.map(...)` replacing top-level `id` with `{count, card, isNonDeck}`; in-process test path needs the fallback | 2026-05-09 |
| 6-002b autonomous overnight implementation | User requested continuous progress with persistent documentation for clean resume | 2026-05-09 |
| ADR-010: search-state snapshot strategy revisited — true blob snapshot + batched MCTS | Action-replay restore makes per-game wall time 20-30 min on RTX 3050; bulk self-play infeasible without throughput investment | 2026-05-06 |
