---
id: 3-001
title: IReplayStore port + Episode JSONL serialization
status: completed
phase: 3
prd-ref: REQ-011
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Define `IReplayStore` in the application layer and the JSONL serialization format for an `Episode`. Replays are how we satisfy REQ-011 (replay viewer) and provide a paper trail for every game any adapter plays.

## Context

### Read (required before starting)

- `docs/architecture/README.md#layer-definitions`
- `python/src/helperbot/domain/episode.py` (from 2-001)
- `docs/prd/full-prd.md#54-game-replays`

### Write (every file that will change)

- `python/src/helperbot/application/ports/replay_store.py` — `IReplayStore` Protocol with `write(episode) -> ReplayId`, `read(replay_id) -> Episode`, `list() -> Iterable[ReplayId]`, `path_for(replay_id) -> Path`
- `python/src/helperbot/domain/episode.py` — extend with `to_jsonl_lines() -> Iterator[str]` and classmethod `from_jsonl_lines(lines)`; round-trip safe
- `python/tests/unit/domain/test_episode_jsonl.py` — round-trip property test using hypothesis

### Depends on

- 2-001

## Acceptance Criteria

- [ ] Round-trip property: every `Episode` serialized to JSONL and parsed back is equal to the original
- [ ] `to_jsonl_lines` is a generator (no eager list construction — large episodes don't blow memory)
- [ ] `IReplayStore` is `@runtime_checkable`

## Verification

```bash
cd python && uv run pytest tests/unit/domain/test_episode_jsonl.py -v
```

Expected: tests pass.

## Notes
