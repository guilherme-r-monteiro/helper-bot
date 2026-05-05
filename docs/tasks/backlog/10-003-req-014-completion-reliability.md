---
id: 10-003
title: REQ-014 acceptance — ≥ 99% legal completion over 1000 games
status: backlog
phase: 10
prd-ref: REQ-014
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Run a 1000-game smoke (release-candidate self-play) and assert < 1% of games end in `bot-internal-error` or `illegal-action`. This is the formal REQ-014 acceptance.

## Context

### Read (required before starting)

- `docs/prd/full-prd.md#REQ-014`
- `docs/decisions/006-node-subprocess-lifecycle.md` (recycling is what makes this achievable)

### Write (every file that will change)

- `evaluations/req-014-completion-reliability/report.md` and `report.json`
- `python/tests/e2e/test_req_014_acceptance.py`

### Depends on

- 10-001
- 1-007 (recycling is required for stability over 1000 games)

## Acceptance Criteria

- [ ] Error rate < 1% over 1000 games
- [ ] If any single error type recurs (same root cause), it's filed as a defect task before sign-off
- [ ] Report committed

## Verification

```bash
cd python && uv run pytest tests/e2e/test_req_014_acceptance.py -v -m slow --timeout=14400
```

Expected: passes within 4-hour timeout.

## Notes
