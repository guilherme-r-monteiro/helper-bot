---
id: 1-007
title: Subprocess recycling per ADR-006 + lifecycle stress test
status: backlog
phase: 1
prd-ref: REQ-014
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Add the per-N-games subprocess recycling logic mandated by ADR-006 to `HeadlessEngineAdapter`, plus a stress test that confirms 500 games complete cleanly with the default recycle interval. This is what makes REQ-014 (≥ 99% completion reliability) achievable in long training runs.

## Context

### Read (required before starting)

- `docs/decisions/006-node-subprocess-lifecycle.md`
- `python/src/helperbot/infrastructure/adapters/headless_engine.py` (from 1-005)

### Write (every file that will change)

- `python/src/helperbot/infrastructure/adapters/headless_engine.py` — add `recycle_after_games: int` parameter (default 200), counter, and a `_maybe_recycle()` method called at game-close; on recycle: graceful shutdown of old subprocess + spawn of new one + emit `engine.subprocess_recycled` metric event
- `python/tests/integration/infrastructure/test_subprocess_lifecycle.py` — stress test:
  - 500 random-vs-random games with `recycle_after_games=50`
  - Asserts exactly 10 recycle events were emitted
  - Asserts `< 1%` of games end with `internal-error` outcome (REQ-014 floor)
  - Asserts memory growth across the run does not exceed 2× baseline (`tracemalloc` snapshot at game 1 and game 500)

### Depends on

- 1-005, 1-006

## Acceptance Criteria

- [ ] `recycle_after_games` parameter is exposed and defaults to 200
- [ ] Recycle is non-blocking from the caller's perspective (next `start_game` call works seamlessly)
- [ ] If the subprocess dies mid-game (kill signal injected by the test), the adapter raises `GameAbortedError` for that game, recycles, and the next game starts cleanly
- [ ] Stress test (500 games) passes with `internal-error` rate < 1%
- [ ] No orphan Node processes after stress test completes

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure/test_subprocess_lifecycle.py -v --timeout=600
```

Expected: stress test passes within timeout; recycle count assertion holds.

## Notes
