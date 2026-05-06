---
id: 4-003
title: helperbot evaluate CLI
status: backlog
phase: 4
prd-ref: REQ-010
created: 2026-05-05
updated: 2026-05-05
---

## Objective

CLI subcommand `helperbot evaluate --player-a <id> --player-b <id> --games N [--seed S] [--deck-pool PATH]` per PRD §9.1. Wires `EvaluateBot` to `HeadlessEngineAdapter` + the evaluation store, with built-in policy registry (`random`, `heuristic`, plus `checkpoint:<path>` later).

## Context

### Read (required before starting)

- `python/src/helperbot/application/usecases/evaluate_bot.py` (from 4-001)
- `python/src/helperbot/infrastructure/cli/helperbot_cli.py`

### Write (every file that will change)

- `python/src/helperbot/infrastructure/cli/evaluate_cmd.py` — Typer subcommand
- `python/src/helperbot/infrastructure/cli/_policy_registry.py` — registry mapping policy IDs to factory functions
- `python/tests/integration/infrastructure/test_evaluate_cmd.py` — invoke the CLI with `random` vs `random` over 10 games; assert exit 0 + report files written

### Depends on

- 4-001, 4-002, 1-005

## Acceptance Criteria

- [ ] `helperbot evaluate --player-a random --player-b random --games 10` exits 0 and writes both report files
- [ ] Unknown policy ID produces a clear error and exit code 2
- [ ] `--seed` makes the run reproducible

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure/test_evaluate_cmd.py -v --no-cov
cd python && uv run pytest -m "not slow"
cd python && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run lint-imports
```

Expected: all invocations return exit code 0. The slow-marked test in test_evaluate_cmd.py exercises the real Node engine and is run by the targeted invocation; the second command verifies the project-wide 80% coverage gate without it.

## Notes
