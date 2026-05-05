---
id: 10-002
title: REQ-013 acceptance — release-candidate ≥ 60% vs heuristic over 200 games
status: backlog
phase: 10
prd-ref: REQ-013
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Run the formal REQ-013 acceptance evaluation: release-candidate vs HeuristicPolicy over 200 games. Win rate ≥ 60%, 95% CI lower bound ≥ 55%.

## Context

### Read (required before starting)

- `docs/prd/full-prd.md#REQ-013`

### Write (every file that will change)

- `evaluations/req-013-rc-vs-heuristic/report.md` and `report.json`
- `python/tests/e2e/test_req_013_acceptance.py`

### Depends on

- 10-001 (same release-candidate; different opponent)

## Acceptance Criteria

- [ ] Win rate ≥ 60%; 95% CI lower bound ≥ 55%
- [ ] Report committed
- [ ] Slow-marked test

## Verification

```bash
cd python && uv run pytest tests/e2e/test_req_013_acceptance.py -v -m slow
```

Expected: passes.

## Notes

If failing, iterate via Phase 6 refinement.
