---
id: 5-003
title: Replay buffer — bounded ring with disk window
status: review
phase: 5
prd-ref: REQ-009
created: 2026-05-05
updated: 2026-05-06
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

- [x] Buffer enforces its capacity (oldest evicted)
- [x] `sample` is reproducible given a seeded RNG
- [x] `save` then `load` reproduces the same buffer (positions and order)

## Verification

```bash
cd python && uv run pytest tests/unit/infrastructure/training/test_replay_buffer.py -v --no-cov
cd python && uv run pytest -m "not slow"
cd python && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run lint-imports
```

Expected: all three invocations return exit code 0. The full-suite pytest covers the project-wide `--cov-fail-under=80` gate; the targeted run is the per-file smoke check.

## Notes

- `ReplayBuffer` wraps a bounded `collections.deque(maxlen=capacity)`; oldest entries are evicted automatically when capacity is reached. `append` rejects non-`EpisodeStep` inputs.
- `sample(batch_size, rng)` draws indices via `rng.integers(0, len(self), size=batch_size)` against a snapshot of current contents and returns a frozen `Batch` dataclass (parallel sequences of states, mcts_visits, actions, rewards). Reproducible given the same seeded `np.random.Generator`.
- Disk format: JSONL header (`{"v":1,"kind":"replay_buffer","capacity":N}`) followed by one line per `EpisodeStep` using the existing `step_to_wire`/`step_from_wire` round-trip from `helperbot.domain.episode`. To keep that helper accessible from the infrastructure layer without leaning on `_`-prefixed internals, public aliases were added at the bottom of `episode.py`.
- `save` writes via `NamedTemporaryFile` + `os.replace` (same atomic pattern as `DiskEvaluationStore`). Header and capacity validations on `load` reject empty files, wrong `kind`, unsupported `v`, non-object headers, and non-positive capacities.
- `pyproject.toml` adds `helperbot.infrastructure.training` to both `--cov` invocations and `[tool.coverage.run] source` so the buffer is gated by the project-wide 80% coverage rule.
- Verified locally: 21/21 unit tests pass on the targeted file; the full non-slow suite stays at 376 passed; project coverage 97.49%; replay_buffer.py at 98% line coverage; ruff/format/mypy/lint-imports all green.

## Review note (2026-05-06)

The first REVIEW pass tripped `PLC0415` on `checkpoint_store.py:32` (`from collections.abc import Mapping as _Mapping` inside `__post_init__`). The offending import had been added by an in-progress 5-004 edit in the same working tree, **not** by 5-003 itself; both `replay_buffer.py` and `episode.py` were always clean. The 5-004 import has since been moved to the module's top-level import block, ruff/format/mypy/lint-imports return exit 0 across the repo, and the full non-slow suite stays at 391 passed. Re-submitting for review.
