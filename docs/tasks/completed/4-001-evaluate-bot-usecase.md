---
id: 4-001
title: EvaluateBot use case + EvaluationReport
status: backlog
phase: 4
prd-ref: REQ-010
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Application-layer use case that runs N games between two named policies and produces an `EvaluationReport`: win rate, 95% CI, average game length, first-vs-second-player breakdown. This is the quantitative spine of every later strength claim.

## Context

### Read (required before starting)

- `docs/architecture/README.md#layer-definitions`
- `python/src/helperbot/domain/policy.py` (from 2-002)
- `python/src/helperbot/application/ports/game_engine.py` (from 1-005)

### Write (every file that will change)

- `python/src/helperbot/application/usecases/evaluate_bot.py` — `EvaluateBot.execute(player_a, player_b, n_games, deck_pool, seed) -> EvaluationReport`
- `python/src/helperbot/domain/evaluation.py` — `EvaluationReport` frozen dataclass
- `python/src/helperbot/domain/_statistics.py` — pure Wilson-score 95% CI computation (no scipy dep)
- `python/tests/unit/application/test_evaluate_bot.py` — mock `IGameEngine` returning canned outcomes; assert win-rate math + CI math correct

### Depends on

- 1-005, 2-001, 2-002

## Acceptance Criteria

- [ ] `EvaluateBot.execute` runs exactly `n_games` games, alternating which policy plays first
- [ ] Wilson-score CI matches reference implementation within 1e-9 on test cases
- [ ] No PyTorch import; no networking
- [ ] First/second-player breakdown is reported separately (helps diagnose first-mover bias)

## Verification

```bash
cd python && uv run pytest tests/unit/application/test_evaluate_bot.py tests/unit/domain/test_evaluation.py tests/unit/domain/test_statistics.py -v --no-cov
cd python && uv run pytest -m "not slow"
cd python && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run lint-imports
```

Expected: all four invocations return exit code 0. The full-suite pytest covers the project-wide `--cov-fail-under=80` gate; the targeted run is the per-file smoke check.

## Notes
