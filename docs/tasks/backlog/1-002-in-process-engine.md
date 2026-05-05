---
id: 1-002
title: in-process-engine.js — wrap keyteki Game construction (lift gameflowwrapper)
status: backlog
phase: 1
prd-ref: REQ-001
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Build the Node-side module that constructs and drives a keyteki `Game` instance directly in-process, lifted from the patterns in `keyteki/test/helpers/gameflowwrapper.js`. This is the engine surface the headless adapter (1-003) wraps; it is also the reference for the local-lobby and live adapters in Phase 8 and Phase 9.

## Context

### Read (required before starting)

- `keyteki/test/helpers/gameflowwrapper.js` — full file; this is the pattern source
- `keyteki/test/helpers/playerinteractionwrapper.js` — for the high-level methods (we will not use them as-is, but their signatures inform our action vocabulary)
- `docs/tech-stack/keyteki.md#a-headless-req-001--direct-in-process-game-construction`
- `docs/architecture/README.md#data-flow`

### Write (every file that will change)

- `node/src/bridge/in-process-engine.js` — exports a class with methods:
  - `constructor(cardData)` — pre-loads card data once
  - `startGame({ deckA, deckB, seed }) -> { gameId, initialState, legalActions }`
  - `applyAction(gameId, action) -> { state, legalActions, terminal }`
  - `closeGame(gameId)`
  - Internally: constructs `new Game(details, { router, cardData })`, sets `started = true`, drives via `cardClicked` and `menuButton`, observes via the engine's own state-emit events
- `node/src/bridge/_card-data.js` — deterministic loader for `keyteki/keyteki-json-data/packs/*.json` returning the `cardsByCode` dictionary expected by Game
- `node/test/integration/in-process-engine.test.js` — vitest spec: construct engine, start a game with two minimal pre-built decks, assert `legalActions` is non-empty, apply a no-op pass action, assert state changes; teardown closes game cleanly

### Depends on

- 0-008
- 1-001 (protocol — used here only for action shape, but the engine module itself is protocol-agnostic)

## Acceptance Criteria

- [ ] `InProcessEngine.startGame` returns an object with `gameId` (string), `initialState` (object), `legalActions` (array of action objects)
- [ ] `applyAction` either returns a new state or returns `{ terminal: { winner, reason } }` when the game ends
- [ ] `closeGame` releases all references to the `Game` instance (verified via a weak-ref check in the test)
- [ ] The vitest integration test starts and steps through ≥ 1 turn of an actual keyteki game without errors
- [ ] No file in this module imports anything from `node/src/inference/` (engine module is policy-agnostic)

## Verification

```bash
cd node && npx vitest run test/integration/in-process-engine.test.js
```

Expected: all tests pass; vitest reports the test as passed.

## Notes
