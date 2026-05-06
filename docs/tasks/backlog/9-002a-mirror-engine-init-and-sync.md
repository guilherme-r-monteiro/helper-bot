---
id: 9-002a
title: Mirror engine — local keyteki kept in lockstep with live game state
status: backlog
phase: 9
prd-ref: REQ-003, REQ-004, REQ-021
created: 2026-05-06
updated: 2026-05-06
---

## Objective

Provide a local "mirror" keyteki instance that is initialized at the start of every live game and kept in lockstep with the canonical game state on thecrucible.online by replaying every observed action. The mirror is what the play-time `MctsPolicy` searches against (per ADR-009) — without it, MCTS strength tiers (`strong` / `expert` / `max`) cannot run live because thecrucible.online does not expose snapshot/restore of its game state. The mirror also handles hidden-info determinization (consistent with the bot's observation history) and reconciles to observed outcomes when the live server resolves a stochastic card effect.

## Context

### Read (required before starting)

- `docs/decisions/009-search-time-game-model.md` — mirror engine design and the cheating boundary it must enforce
- `docs/decisions/006-node-subprocess-lifecycle.md` — subprocess lifecycle pattern the mirror reuses
- `docs/decisions/010-live-deployment-policy.md` (from 9-001) — agreed live-play constraints
- `node/src/bridge/in-process-engine.js` — keyteki Game lifecycle the mirror reuses
- `node/src/bridge/snapshot.js` (from 6-000) — snapshot/restore RPC the mirror exposes to MCTS
- `node/src/inference/mcts/policy.js` (from 7-007) — the consumer of the mirror's `IDeterminizedEngineAccess` port

### Write (every file that will change)

- `node/src/bridge/mirror-engine.js` — `MirrorEngine` class: `init(deckA, deckB, observedSeed?)`, `applyObservedAction(action)`, `reconcileStochastic(observedOutcome)`, `sampleDeterminization(rng)`, `snapshotForSearch()`, `restoreFromSearch(blob)`, `dispose()`
- `node/src/bridge/_divergence_guard.js` — when the live server rejects a proposed action that the mirror considered legal, log a structured divergence event, fall back to a conservative action choice, and emit `mirror.divergence_detected` to metrics
- `node/src/bridge/live-bridge.js` (extending the file from 9-002) — wire the mirror into the live message loop
- `node/test/integration/mirror-engine.test.js` — replay a recorded live game from `replays/<game-id>.jsonl` against the mirror; assert no divergence
- `node/test/integration/mirror-determinization-no-cheating.test.js` — captured trace asserts no observation-hidden field is read by the mirror's determinization sampler beyond what the bot has observed
- `python/tests/integration/test_strength_live_local_parity.py` — slow test, opt-in (`requires-live-credentials`): run 50 games each at `expert` strength, local-lobby vs mirror-backed live, assert win rate against the heuristic differs by ≤ 5pp

### Depends on

- 6-000 (snapshot/restore RPC)
- 6-009 (determinization sampler — Python reference; Node mirror reuses the algorithm)
- 7-007 (Node-side MCTS that consumes the mirror)
- 8-001 (local-lobby-bridge as the structural template)
- 9-001 (live deployment approval)
- 9-002 (live-bridge to wire the mirror into)

## Acceptance Criteria

- [ ] Mirror initializes from a `game_started` event with both deck identities and matches the live server's initial observation byte-for-byte for the bot's perspective
- [ ] After replaying a 30-turn recorded game, the mirror's observation matches the recorded observation at every step from the bot's perspective
- [ ] When the live server resolves a stochastic card effect (e.g. random discard target), `reconcileStochastic` updates the mirror to match the observed outcome and any divergence in subsequent observations is zero
- [ ] When the live server rejects a proposed action that the mirror considered legal, divergence guard fires: structured log, metric emitted, fallback action chosen, game continues without crash
- [ ] Determinization sampler (mirror's hidden-state samples) reads only the observation history the bot has accumulated — non-cheating audit test passes
- [ ] Live-vs-local strength parity test (slow, opt-in): at `expert` strength against the heuristic, win rate differs by ≤ 5pp between mirror-backed live and direct local
- [ ] Mirror subprocess lifecycle reuses the ADR-006 recycle pattern (every N games)

## Verification

```bash
cd node && npx vitest run test/integration/mirror-engine.test.js
```

Expected: passes — replay against mirror produces no divergence on a recorded game.

```bash
cd node && npx vitest run test/integration/mirror-determinization-no-cheating.test.js
```

Expected: passes — non-cheating audit green.

```bash
HELPERBOT_LIVE_TEST=1 cd python && uv run pytest tests/integration/test_strength_live_local_parity.py -v -m slow
```

Expected (with credentials configured): passes — live and local strength within ≤ 5pp at `expert` tier.

## Notes

The mirror is the play-time counterpart of the training-time `IPerfectInfoEngineAccess`. By construction it cannot expose hidden state — its API surface is `IDeterminizedEngineAccess` only. This is enforced by the Node module structure: `mirror-engine.js` does not export anything that grants raw access to the opponent's `hand` or undrawn `deck`, only sampled determinizations of them.
