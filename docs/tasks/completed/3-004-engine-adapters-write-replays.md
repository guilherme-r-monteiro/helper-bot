---
id: 3-004
title: Engine adapters write replays at game close
status: completed
phase: 3
prd-ref: REQ-011
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Wire `HeadlessEngineAdapter` to persist a replay via `IReplayStore` whenever a game closes. After this task, every game played by any adapter has a recoverable record on disk.

## Context

### Read (required before starting)

- `python/src/helperbot/infrastructure/adapters/headless_engine.py` (from 1-005, 1-007)
- `python/src/helperbot/infrastructure/adapters/jsonl_replay_store.py` (from 3-002)

### Write (every file that will change)

- `python/src/helperbot/infrastructure/adapters/headless_engine.py` — accept an optional `IReplayStore` in the constructor; on `close_game`, build the `Episode` from the per-game action log and call `store.write(episode)`
- `python/tests/integration/infrastructure/test_headless_records_replay.py` — drive a short random game; assert a replay file is created and is parseable by `JsonlReplayStore.read`

### Depends on

- 1-005, 3-002

## Acceptance Criteria

- [ ] Adapter without a configured replay store still works (replays are optional, not mandatory)
- [ ] When configured, every closed game produces exactly one replay file
- [ ] If `replay_store.write` raises, the adapter logs and continues — replay write failure does not crash the calling code

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure/test_headless_records_replay.py -v
```

Expected: tests pass.

## Notes
