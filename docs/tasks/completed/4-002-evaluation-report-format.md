---
id: 4-002
title: Evaluation report — Markdown + JSON output
status: backlog
phase: 4
prd-ref: REQ-010
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Persist `EvaluationReport` as both human-readable Markdown (`evaluations/<eval-id>/report.md`) and machine-readable JSON (`evaluations/<eval-id>/report.json`) per PRD §5.3.

## Context

### Read (required before starting)

- `python/src/helperbot/domain/evaluation.py` (from 4-001)

### Write (every file that will change)

- `python/src/helperbot/infrastructure/adapters/disk_evaluation_store.py` — writer producing both files atomically (`.tmp` + rename)
- `python/tests/unit/infrastructure/test_evaluation_report_format.py` — assert Markdown contains the headline win rate and CI; assert JSON parses to a dict with the expected keys

### Depends on

- 4-001

## Acceptance Criteria

- [ ] Markdown is human-readable at a glance (headline win rate first; tables for breakdowns)
- [ ] JSON is a flat enough structure for downstream programmatic comparison
- [ ] Both files are atomic (no partial files on interrupt)

## Verification

```bash
cd python && uv run pytest tests/unit/infrastructure/test_evaluation_report_format.py -v --no-cov
cd python && uv run pytest -m "not slow"
cd python && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run lint-imports
```

Expected: all invocations return exit code 0.

## Notes
