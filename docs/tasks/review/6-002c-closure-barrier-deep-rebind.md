---
id: 6-002c
title: Closure-barrier deep rebind — fix `_rebindClosures` reattaching wrong `this`
status: review
phase: 6
prd-ref: REQ-014
created: 2026-05-10
updated: 2026-05-10
---

## Status: All three failure modes resolved

Phase-1 and phase-2 fixes shipped on `feat/phase-6-search-time-game-model`:

- `59268b3` — Phase 1: prune `SimpleStep` with missing `continueFunc`; prune
  `HandlerMenuPrompt` with stripped `properties`.
- `f359c2d` — Phase 2: in `_rebindClosures`, drop `self-method-no-args`
  closures whose owner is unreachable in the referrer graph (instead of
  falling through to `_reevalClosure(src, bearer.instance)` which re-evals
  the closure with `this = SimpleStep` and crashes at runtime).

Verification: 3/3 vitest regression tests
(`node/test/unit/bridge/blob-snapshot-prune-regression.test.js`); local
Python `MctsPolicy(simulations=200)` repro went from 0/0 successful steps
to 8/8 with zero `worker.error`. The next blocker for 6-007 is throughput,
filed as `docs/tasks/backlog/6-002d-blob-ipc-throughput.md`.

## Objective

Continue the closure-barrier work begun under 6-002c diagnosis. Two prune-style
fixes have already shipped (SimpleStep with missing continueFunc, HandlerMenuPrompt
with stripped properties). Remaining issue: `_rebindClosures` reattaches some
closures with the wrong lexical `this`, surfacing as
`this.checkForPhaseEnding is not a function` deeper in the keyteki pipeline.

## Context

### Read (required before starting)

- `node/src/bridge/blob-snapshot.js` — `_rebindClosures` (≈line 649), `_pickClosureThis` (≈line 695).
- `node/test/unit/bridge/blob-snapshot-prune-regression.test.js` — the two
  shipped prune fixes (depth-1 second Start the Game; house-pick after restore).
- `keyteki/server/game/gamesteps/main/actionwindow.js` — line 15/19/46:
  `this.game.queueSimpleStep(() => this.checkForPhaseEnding())` is one path
  whose closure `this` (an ActionWindow) is not currently rebound.
- `docs/decisions/010-search-state-snapshot-strategy.md` (path B closure-barrier).

### Write (every file that will change)

- `node/src/bridge/blob-snapshot.js` — extend `_pickClosureThis` to handle
  ActionWindow / Phase / TurnFlow closures whose source contains
  `this.<methodName>()` and whose owner can be located via the referrer
  graph. Likely also tighten the fallback to never bind to `Game` when a more
  specific class implements the called method.
- `node/test/unit/bridge/blob-snapshot-prune-regression.test.js` — add a
  3rd regression: drive 5 actions, snapshot, restore, apply 8 candidate
  legal actions; assert all complete without
  `this.checkForPhaseEnding is not a function`.
- `node/test/unit/bridge/blob-snapshot-rebind.test.js` — new focused unit
  test for `_rebindClosures` that exercises ActionWindow + nested step
  closures.

### Depends on

- 6-002b (prompt prune Path B) — already landed.
- 6-002c initial fixes (SimpleStep + missing-properties HandlerMenuPrompt
  prunes) — landed in this branch.

## Acceptance Criteria

- [ ] After 5 random actions on seed 100, snapshot+restore+apply each of the
      8 legal child actions completes without throwing
      `this.checkForPhaseEnding is not a function`.
- [ ] `python/tests/integration/_repro_step5.py` (added in this task)
      runs `MctsPolicy(simulations=200, batch_size=16)` for 8 consecutive
      moves on a real game without any `worker.error` events.
- [ ] Continuous training loop on gpu-host with the production-scale
      config (`train.alphazero.1h-stability.yaml`, 200 sims, 8 workers)
      reaches game-completion error rate < 1% measured over the first
      100 episodes drained.

## Verification

```bash
cd node && npm test -- --run blob-snapshot
cd python && uv run pytest tests/integration/_repro_step5.py -v --no-cov
```

Expected: regression tests green; repro completes 8 moves with zero errors.

```bash
ssh gpu-host 'cd ~/helper-bot && git pull && bash /tmp/run-6-007.sh'
```

Expected: tail `/tmp/6-007-train.log` shows train.step events landing
within ~10 minutes; `worker.error` channel count stays under 1% of
`worker.episode_completed` count.

## Notes

The diagnosis transcript (this session) walks through three failure modes,
each surfaced after fixing the prior one:

1. `this.continueFunc is not a function` — SimpleStep with no continueFunc.
   **Fix shipped:** prune SimpleStep when `typeof continueFunc !== 'function'`.
2. `Cannot read properties of undefined (reading 'N')` — HandlerMenuPrompt
   whose `properties.handlers` was stripped (functions don't survive JSON).
   **Fix shipped:** prune HandlerMenuPrompt when `properties` is missing or
   when none of `handlers` / `cardHandler` / `choiceHandler` are present.
3. `this.checkForPhaseEnding is not a function` — `_rebindClosures` reattaches
   a SimpleStep closure but `_pickClosureThis` selects the wrong owner
   (Game instance) instead of the ActionWindow that defines the method.
   **Open** — this task.

The path of investigation: replicate locally with the same depth-of-snapshot
pattern that MctsPolicy creates, and instrument `_pickClosureThis` to log
which closure source/method is being rebound to which class. The closure
source `() => this.checkForPhaseEnding()` clearly identifies the ActionWindow
owner in the referrer graph; the fallback to `Game` is the bug.
