---
id: 6-006
title: Continuous interleaved self-play + training loop
status: backlog
phase: 6
prd-ref: REQ-004
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Wire the worker pool and trainer to run continuously and interleaved per ADR-004 — workers always producing, trainer always consuming. Workers reload the current network from a symlink updated by the trainer on promotion.

## Context

### Read (required before starting)

- `docs/decisions/004-continuous-interleaved-selfplay.md`
- `python/src/helperbot/application/usecases/train_policy.py` (refined throughout phase)

### Write (every file that will change)

- `python/src/helperbot/application/usecases/train_policy.py` — final shape; multiprocessing worker pool with `spawn` start method; symlink-based network distribution
- `python/src/helperbot/infrastructure/training/_worker.py` — worker entry point invoked by `multiprocessing`
- `python/tests/integration/infrastructure/test_continuous_loop.py` — runs 5-minute smoke run; asserts ≥ 1 promotion event; asserts no orphan workers after shutdown

### Depends on

- 6-005

## Acceptance Criteria

- [ ] Workers and trainer run in parallel processes within one CLI invocation
- [ ] Network reload is atomic (symlink rename) — workers never see a partial file
- [ ] Graceful shutdown: SIGINT to trainer cleanly stops all workers, persists final checkpoint, writes summary

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure/test_continuous_loop.py -v -m slow --timeout=600
```

Expected: passes within 10 minutes.

## Notes
