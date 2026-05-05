---
id: 5-003
title: Replay buffer — bounded ring with disk window
status: backlog
phase: 5
prd-ref: REQ-009
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Bounded replay buffer (ring) holding the most recent K episodes/positions, with disk persistence so a long training run can be paused and resumed. Trainer samples minibatches from this buffer.

## Context

### Read (required before starting)

- `docs/architecture/README.md#data-flow`
- `docs/decisions/004-continuous-interleaved-selfplay.md`

### Write (every file that will change)

- `python/src/helperbot/infrastructure/training/replay_buffer.py` — `ReplayBuffer` with `append(episode_step)`, `sample(batch_size, rng) -> Batch`, `__len__`, `save(path)`, `load(path)`
- `python/tests/unit/infrastructure/training/test_replay_buffer.py` — append past capacity; sample distribution; save/load round-trip

### Depends on

- 2-001

## Acceptance Criteria

- [ ] Buffer enforces its capacity (oldest evicted)
- [ ] `sample` is reproducible given a seeded RNG
- [ ] `save` then `load` reproduces the same buffer (positions and order)

## Verification

```bash
cd python && uv run pytest tests/unit/infrastructure/training/test_replay_buffer.py -v
```

Expected: tests pass.

## Notes
