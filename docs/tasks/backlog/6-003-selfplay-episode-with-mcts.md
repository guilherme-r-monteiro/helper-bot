---
id: 6-003
title: RunSelfPlayEpisode — record MCTS visit distributions
status: backlog
phase: 6
prd-ref: REQ-004
created: 2026-05-05
updated: 2026-05-05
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
