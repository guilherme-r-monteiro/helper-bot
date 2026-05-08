---
id: 6-003
title: RunSelfPlayEpisode — record MCTS visit distributions
status: completed
phase: 6
prd-ref: REQ-004
created: 2026-05-05
updated: 2026-05-07
---

## Objective

Update `RunSelfPlayEpisode` to invoke `MctsPolicy` and record per-decision MCTS visit distributions in each `EpisodeStep`. These distributions are the supervised training target for the policy head (cross-entropy against visits).

## Context

### Read (required before starting)

- `python/src/helperbot/application/usecases/run_self_play_episode.py` (skeleton from earlier work; refine here)
- `python/src/helperbot/infrastructure/policies/mcts_policy.py` (from 6-002)

### Write (every file that will change)

- `python/src/helperbot/application/usecases/run_self_play_episode.py` — accept any `Policy` that returns visits; record visits when present
- `python/tests/integration/infrastructure/test_selfplay_episode_with_mcts.py` — drive a short game with MCTS; assert the episode contains visit distributions for every decision step

### Depends on

- 5-006, 6-002

## Acceptance Criteria

- [ ] Every decision step has a non-None `mcts_visits` field when MCTS policy is used
- [ ] Visits sum to the configured simulation count
- [ ] Random/Heuristic policies still work (mcts_visits is None for them)

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure/test_selfplay_episode_with_mcts.py -v
```

Expected: passes.

## Notes

## Implementation (2026-05-07)

The self-play loop already lives inside `TrainPolicy._play_one_game` (no separate `RunSelfPlayEpisode` use case file existed; the task description's "skeleton from earlier work" refers to that method).

Changes:
- `python/src/helperbot/application/usecases/train_policy.py`:
  - `_TrainingSample` gains `mcts_visits: MctsVisits | None = None` (kept Optional so non-MCTS policies record `None`).
  - `_play_one_game` calls `data_collector.set_active_handle(view.game_id)` via `getattr` when the policy supports it — required by `MctsPolicy` so it can `snapshot` the active engine state. Random/Heuristic policies do not expose `set_active_handle`, so the call is skipped.
  - `chosen, _ = self.data_collector.select_action(...)` is now `chosen, visits = ...` and `visits` is threaded onto the sample (both at collection time and after the terminal-reward rewrite that produces the finalized samples).
- `python/tests/integration/infrastructure/test_selfplay_episode_with_mcts.py`:
  - `_SelfPlayStubEngine` satisfies both `IGameEngine` (start_game/observe/apply_action/close) and `IExpandEngine` (snapshot/restore) so the test runs in-process without the node bridge — fast (< 2 s), no `slow` marker.
  - `test_mcts_self_play_records_visits_for_every_step`: drives 6 steps with simulations=8 and asserts every sample has `MctsVisits` whose counts sum to 8 across the 3 branching actions.
  - `test_random_self_play_records_no_visits`: same loop with `RandomPolicy`; every sample's `mcts_visits` is None.
  - `_NullCheckpointStore`/`_NullRunRecorder`/`_NullMetricsSink` use structural typing (no Protocol subclassing).

`_train_one_step` was deliberately left untouched — recording visits is 6-003's scope; consuming them as a cross-entropy target is 6-004's. The current trainer still uses chosen-action one-hot until 6-004 lands.

## Review (2026-05-07)

**Result:** PASS

- `pytest tests/integration/infrastructure/test_selfplay_episode_with_mcts.py -v` → 2/2 pass.
- `pytest tests/ -q -m "not slow"` → 500 passed (498 + 2 new), 13 deselected, coverage 90.25%.
- mypy + ruff clean on `train_policy.py` and the new integration test.
