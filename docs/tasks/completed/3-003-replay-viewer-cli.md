---
id: 3-003
title: helperbot replay <game-id> — step-through replay viewer
status: completed
phase: 3
prd-ref: REQ-011
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Ship the CLI subcommand for REQ-011: a step-through replay viewer that lets the developer inspect any recorded game action-by-action, showing the engine state and (when present) the policy distribution and value estimate at each decision point.

## Context

### Read (required before starting)

- `python/src/helperbot/application/ports/replay_store.py` (from 3-001)
- `python/src/helperbot/infrastructure/adapters/jsonl_replay_store.py` (from 3-002)
- `python/src/helperbot/infrastructure/cli/helperbot_cli.py`

### Write (every file that will change)

- `python/src/helperbot/application/usecases/replay_game.py` — `ReplayGame` use case, takes `IReplayStore` port, returns a `ReplaySession` iterator
- `python/src/helperbot/infrastructure/cli/replay_cmd.py` — Typer subcommand `replay`; interactive mode (next/prev/quit) + `--no-interactive` for stdout dump
- `python/tests/integration/infrastructure/test_replay_cmd.py` — non-interactive mode end-to-end against a fixture replay

### Depends on

- 3-001, 3-002

## Acceptance Criteria

- [ ] `uv run helperbot replay <game-id> --no-interactive` prints every step
- [ ] Interactive mode supports `n` (next), `p` (prev), `q` (quit) keystrokes
- [ ] When a step contains policy logits + value, those are rendered alongside the state
- [ ] Missing `<game-id>` produces a clear error and exit code 2

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure/test_replay_cmd.py -v
```

Expected: tests pass.

## Notes
