---
id: 4-004
title: REQ-005 acceptance — heuristic ≥ 95% vs random over 200 games
status: backlog
phase: 4
prd-ref: REQ-005
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Run the formal REQ-005 acceptance evaluation: HeuristicPolicy vs RandomPolicy over 200 games on the documented evaluation deck pool; assert win rate ≥ 95%. If it fails, refine HeuristicPolicy until it does — REQ-005 is a hard acceptance criterion.

## Context

### Read (required before starting)

- `docs/prd/full-prd.md#REQ-005`
- `python/src/helperbot/infrastructure/policies/heuristic_policy.py` (from 2-006)
- `python/src/helperbot/infrastructure/cli/evaluate_cmd.py` (from 4-003)

### Write (every file that will change)

- `python/src/helperbot/data/eval_deck_pool.json` — committed list of deck identifiers used for all evaluation runs (REQ-012, REQ-013 reuse this)
- `evaluations/req-005-heuristic-vs-random/report.md` and `.json` — the canonical acceptance evidence (committed)
- `python/tests/integration/infrastructure/test_req_005_acceptance.py` — re-runs the 200-game eval as a slow test; asserts win rate ≥ 95% (allows occasional noise; if it fails CI, the heuristic itself needs refinement, not the test)

### Depends on

- 4-003, 2-006, 4-006

## Acceptance Criteria

- [ ] Eval over 200 games shows HeuristicPolicy win rate ≥ 95% with 95% CI lower bound ≥ 90%
- [ ] Report files committed under `evaluations/req-005-heuristic-vs-random/`
- [ ] Test marked `@pytest.mark.slow`; nightly CI runs it; default CI does not

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure/test_req_005_acceptance.py -v -m slow --no-cov
cd python && uv run pytest -m "not slow"
cd python && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run lint-imports
test -f ./evaluations/req-005-heuristic-vs-random/report.md && test -f ./evaluations/req-005-heuristic-vs-random/report.json
```

Expected: all four invocations return exit code 0. The slow test runs the 200-game heuristic-vs-random evaluation and asserts `win_rate_a >= 0.95` AND `ci_95.lower >= 0.90`; the second gates project-wide coverage; the third enforces lint/format/types/layer rules; the last confirms the canonical acceptance evidence files are present and committed.

## Notes

If acceptance fails, file `2-NNN-refine-heuristic-*.md` tasks in backlog and iterate on `_heuristic_rules.py` until it passes. Do NOT lower the threshold.

The heuristic baseline against which 4-006 retunes is informed by `crucibot/`'s `PlannedMove.rateMove()` linear scorer (see `4-006` Notes → "Reference scorer"). If this 200-game evaluation falls short of 95%, prefer re-tuning the weights of the ported scorer (or expanding the per-decision categories `play / discard / reap / fight / action / ignore` from crucibot's `evaluateBestMoves`) before considering structural changes.
