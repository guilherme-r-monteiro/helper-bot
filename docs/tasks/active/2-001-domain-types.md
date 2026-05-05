---
id: 2-001
title: Domain types — Action, GameState, Outcome, Reward, Episode
status: backlog
phase: 2
prd-ref: REQ-015
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Define the immutable, framework-free value objects in `python/src/helperbot/domain/` that every layer above will consume. These are the words the architecture speaks; their shape determines the system's vocabulary.

## Context

### Read (required before starting)

- `docs/architecture/README.md#domain-layer`
- `docs/tech-stack/keyteki.md#game-class--key-methods-the-action-surface` — Action shape mirrors keyteki

### Write (every file that will change)

- `python/src/helperbot/domain/action.py` — `ActionKind` enum (`CARD_CLICKED | MENU_BUTTON`); `Action` frozen dataclass; serializer
- `python/src/helperbot/domain/state.py` — `GameState` frozen dataclass with `engine_view: Mapping`, `content_hash: str`
- `python/src/helperbot/domain/outcome.py` — `Outcome` enum (`WINNER | LOSER | DISCONNECTED | INTERNAL_ERROR`); `TerminalReason` enum
- `python/src/helperbot/domain/episode.py` — `Episode` dataclass: `Sequence[EpisodeStep]`; `EpisodeStep` with `(observation, mcts_visits, action, reward)`; `terminal_reward(outcome) -> Reward` function (per ADR-005)
- `python/src/helperbot/domain/errors.py` — `IllegalActionError`, `GameAbortedError`, `EncoderUnknownCardError`, `InvalidDeckError`
- `python/tests/unit/domain/test_action.py`, `test_state.py`, `test_episode.py` — unit tests covering immutability, equality, serialization, reward back-fill

### Depends on

- 0-008

## Acceptance Criteria

- [ ] All domain dataclasses are `frozen=True` and pass `mypy --strict`
- [ ] `terminal_reward` is the only function in the codebase that produces a `Reward` value (verified by `grep`)
- [ ] No file in `domain/` imports from `application/` or `infrastructure/` (lint-imports passes)
- [ ] Coverage on `domain/` is 100% after this task

## Verification

```bash
cd python && uv run pytest tests/unit/domain -v --cov=helperbot.domain --cov-report=term-missing && uv run lint-imports
```

Expected: all tests pass; domain coverage = 100%; lint-imports exit 0.

## Notes
