---
id: 3-002
title: JsonlReplayStore — disk-backed adapter
status: completed
phase: 3
prd-ref: REQ-011
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Disk-backed `IReplayStore` implementation that writes one JSONL file per game under `replays/<game-id>.jsonl`. Adapters use this to persist game replays (REQ-011 + auxiliary support for REQ-008 reproducibility).

## Context

### Read (required before starting)

- `python/src/helperbot/application/ports/replay_store.py` (from 3-001)

### Write (every file that will change)

- `python/src/helperbot/infrastructure/adapters/jsonl_replay_store.py` — `JsonlReplayStore(IReplayStore)`; `write` is atomic (write to `.tmp`, fsync, rename); `read` streams; `list` walks the replay directory
- `python/tests/integration/infrastructure/test_jsonl_replay_store.py` — full round-trip test using `tmp_path`; concurrent-write test (two writes to two game IDs do not interfere); kill-during-write test (asserts no partial files leak)

### Depends on

- 3-001

## Acceptance Criteria

- [ ] Atomicity: an interrupted write never produces a `.jsonl` file in an invalid state — only a `.tmp` file (which subsequent `read` ignores)
- [ ] `write` and `read` are inverses for the same `replay_id`
- [ ] `list` is deterministic (sorted)
- [ ] No file in `application/` imports this adapter (lint-imports check)

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure/test_jsonl_replay_store.py -v
```

Expected: tests pass.

## Notes
