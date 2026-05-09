---
updated: 2026-05-09T14:56:41Z
mode: BUILD
phase: 6
---

## Current State

**Mode:** BUILD
**Active task:** 6-002b true-blob snapshot — closure rebinding, per-engine RNG, ability shallow-patch all landed; **16/16 node unit + 1/5 parity integration + 5/5 python integration tests passing**; remaining 4 parity-integration failures share a single cause (HandlerMenuPrompt closures with captured outer-scope variables — runtime context unrecoverable from snapshot)
**Tasks in review:** none
**Phase:** 6 of 11 — MCTS + AlphaZero
**PRD status:** Approved (REQ-021 added 2026-05-06)
**Architecture status:** Approved (ADR-010 needs minor amendment — closure barrier confirmed but largely addressable)
**Branch tip:** `feat/phase-6-search-time-game-model` at `904263f` (clean working tree apart from .claude/, evaluation artifacts, and python/runs/ debris not relevant to this task)

## Resume Here

**Read first:** `docs/tasks/active/6-002b-true-blob-snapshot.md` — has the full progress log
across three Implementation Notes sections (overnight 2026-05-09 01:15, continuation 08:00,
continuation 13:00). The "Final remaining work" section at the very bottom describes the
last open issue (captured-variable closures in `HandlerMenuPrompt.properties.handlers[]`).

**Current commits on this task (newest first):**

- `904263f` feat(6-002b): shallow ability patch + BFS bugfix → 16/16 unit + 1/5 parity
- `9bce8db` feat(6-002b): per-engine RNG + card abilities rebuild + smarter closure binding
- `ed9d1b5` feat(6-002b): generalize closure capture + free-variable injection
- `a0afacd` feat(6-002b): true-blob snapshot foundation — 13/16 unit + 4/5 py-int passing
- `02c259e` test(6-002b): RED suite for true-blob snapshot

**Files that hold the current implementation:**

- `node/src/bridge/blob-snapshot.js` — main module (~700 lines). Walker, restore, closure
  rebinding, ability rebuild + shallow patch, referrer index.
- `node/src/bridge/_seeded-random.js` — `mulberry32` exposes live `state` getter/setter,
  `withSwappedRandom` helper.
- `node/src/bridge/in-process-engine.js` — per-game `entry.rng`, `withSwappedRandom`
  around `applyAction`, `_restoreFromBlob` populates rng from `blob.rngState`.
- `node/src/bridge/snapshot.js` — mode dispatch (`MODE_REPLAY` vs `MODE_BLOB`), unchanged
  this session.
- `node/src/bridge/engine-bridge.js` — no longer calls `patchGlobalMathRandom` (per-engine
  rng owns it now).
- `python/src/helperbot/infrastructure/adapters/headless_engine.py` — sends `mode` flag.

**Test commands to verify state:**

```bash
cd node && npm test -- test/unit/bridge/blob-snapshot.test.js
# Expected: 16/16 passing, p99 wall-time < 50 ms

cd node && npm test
# Expected: 58/64 (4 parity games + 0 other = same 4 parity failures, all integration)
# Wait: actually 60/64 since unit tests added 2; 4 parity failures total

cd python && uv run pytest tests/integration/infrastructure/adapters/test_blob_snapshot_*.py -v -m slow
# Expected: 5/5 passing

cd python && uv run pytest tests/unit -q --no-cov
# Expected: 422/422 passing
```

## What's Left for 6-002b

The remaining 4 parity-integration test failures (`test/integration/bridge/snapshot-mode-parity.test.js`
games 1, 2, 3, 4) all share **one architectural limitation**: prompt-handler closures that
capture runtime variables from the surrounding `card.use()` invocation.

### Concrete failure example

Game 0 was the simplest because no card.use() prompts fire during the 200 follow-up
actions. Games 1–4 hit prompts where:

- `card.use()` builds `let handlers = legalActions.map((action) => () => { let context =
  action.createContext(player); ...; this.game.resolveAbility(context); })`. Each handler
  captures `action`, `player`, `ignoreHouse`.
- Handlers stored on `properties.handlers[]` (a plain object) before being passed to
  `game.promptWithHandlerMenu`.
- Snapshot: walker drops functions in plain objects (only captures function fields on
  class instances). Handlers are gone.
- Restore: `_reevalClosure` only injects `{classRegistry, EVENTS, _, game}` into scope.
  `action`, `player`, `ignoreHouse` are unresolvable identifiers → reeval throws
  `propertyFactory is not defined` / `cardCondition is not defined` / similar on first
  invocation.
- Engine catches the throw via `BaseStepWithPipeline.continue` → `game.reportError` →
  `_DEFAULT_ROUTER.handleError = (_, e) => throw e`. The throw propagates and is reported
  as a hash mismatch by the test.

The captured-variable problem is the core of ADR-010's "closure barrier" finding. Two
deferred resolution paths, both invasive:

1. **Re-queue the prompt at restore.** Walk back from the active `HandlerMenuPrompt` to
   the step that queued it (e.g., `ActionWindow`), re-call its `menuCommand('done')` /
   `card.use()`, recreate the prompt with live closures. Requires either a custom
   `_queuedBy` field set at queue time (thin keyteki monkey-patch on
   `game.promptWithHandlerMenu`) or a structural inference that finds the queueing step.
2. **Drop the active prompt and re-derive.** Skip restoring `HandlerMenuPrompt` instances
   from the snapshot; let the next legal-action enumeration trigger fresh prompt
   creation. Less exact, simpler implementation, but loses any user-side state captured
   in the prompt (rare for autonomous play).

Both warrant a separate task. The blob path is **already correct for the steady-state
case** (no active interactive prompt at snapshot time), which is the dominant case for
MCTS rollout snapshots — search-time snapshots are typically taken between actions, not
mid-prompt.

### After plain-object closure capture lands (or is deferred)

3. **Verify perf still fits 50 ms p99.** The current implementation barely fits at depth
   500 (p99 hovers ~48–51 ms across runs). Plain-object closure capture would add walker
   cost; expect +1–2 ms p99.
4. **Flip the default `snapshot_mode` to `blob`** in `engine-bridge.js` + `headless_engine.py`
   per the original task spec, then update `docs/status.md`.
5. **Move task file from active/ to completed/.**

## Last Session Summary

**What was done (2026-05-09 ~10:30 → 14:56 UTC):**

This session resumed from `9bce8db` (per-engine RNG + card abilities rebuild + smarter
closure binding) and pushed two more architectural fixes:

1. **BFS bugfix** in `_findOwnerByMethodGlobally` — stop at the first BFS layer with a
   match, return non-Game owner only when one exists at that layer. Fixes
   `() => this.beginRound()` getting wrongly bound to a Player instance (which also has
   `beginRound`) at depth 3 instead of the Game at depth 2.

2. **`_patchAbilityShallow`** — keep old ability instances in `card.abilities`, copy
   over each fresh ability's function fields (useCondition, condition, match, effect),
   plain-object children (when, then, properties, target) via deep closure copy, and
   class-instance fields used by the runtime (gameAction, effect, cost, target, targets)
   replaced wholesale because `GameAction` state is too entangled to deep-copy. Fresh TAs
   created during `setupAbilities` are unregistered from `game._events`; old TAs (now
   patched) are re-registered. game._events ends up with one set of handlers.

The combined effect: cross-path follow-up tests (depth 25, 100, 250) all pass; one of
five parity-integration games passes (game 0); the other four fail due to runtime
captured-variable closures (the deferred work above).

**Why it stopped here:** the captured-variable closure problem requires invasive work
(monkey-patch + re-queue, or drop-and-rederive) that's a separate task. The
steady-state blob path is correct, which is enough to unblock MCTS rollouts.

## Blockers

- **Captured-variable closures in `HandlerMenuPrompt.properties.handlers[]`** — full
  description in `docs/tasks/active/6-002b-true-blob-snapshot.md` § "Final remaining
  work". Two deferred resolution paths.
- **REQ-003 (live thecrucible.online deployment)** — Phase 9 task `9-001`. Not blocking
  Phase 6.

## Recent Decisions

| Decision | Rationale | Date |
|---|---|---|
| Shallow-patch old ability instances rather than replace | Replacing `card.abilities.actions/reactions` with fresh instances broke pipeline contexts holding old refs; rolling back to snapshot arrays left stale `propertyFactory` closures. Shallow-patching the old instances with fresh function fields, plain-object children, and runtime class-instance fields keeps identity stable while restoring functionality | 2026-05-09 |
| Closure-binding BFS stops at first match layer | Prior heuristic preferred non-Game across all BFS layers, which bound `() => this.beginRound()` to Player (which also has beginRound) at depth 3 instead of Game at depth 2 | 2026-05-09 |
| Per-engine `Math.random` with state in blob | Two engines sharing global rng caused uuid divergence in cross-path follow-up tests; per-game rng + `withSwappedRandom` isolates them; `rngState` in blob lets blob-restored games inherit the correct rng state | 2026-05-09 |
| Option A: rebuild card abilities at restore | `card.setupAbilities()` regenerates the closures that `CardEffect.condition`/`match` need; freshly-constructed templates patch existing CardEffects; `_cardNeedsAbilityRebuild` skips cards with no active effects to keep p99 < 50 ms | 2026-05-09 |
| Closure barrier identified — ADR-010 Rationale needs amendment | keyteki stores closures as instance fields (CardEffect.condition, TriggeredAbility callbacks, etc.); ADR claim that "functions live on the prototype chain... not on instance fields" is partially incorrect; substantial re-instantiation work required | 2026-05-09 |
| InProcessEngine.startGame now calls patchGlobalMathRandom internally | Source and replay-restored games used different RNG states (only bridge command path patched); now both consistent | 2026-05-09 |
| _expandDeckCards falls back to entry.card.id | Deck.prepare() mutates `data.cards = data.cards.map(...)` replacing top-level `id` with `{count, card, isNonDeck}`; in-process test path needs the fallback | 2026-05-09 |
| ADR-010: search-state snapshot strategy revisited — true blob snapshot + batched MCTS | Action-replay restore makes per-game wall time 20-30 min on RTX 3050; bulk self-play infeasible without throughput investment | 2026-05-06 |
