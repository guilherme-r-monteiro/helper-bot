---
id: 10-001
title: REQ-012 acceptance — release-candidate ≥ 95% vs random over 200 games
status: backlog
phase: 10
prd-ref: REQ-012
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Run the formal REQ-012 acceptance evaluation against the release-candidate model: 200 games on the documented evaluation deck pool. Win rate ≥ 95%.

## Context

### Read (required before starting)

- `docs/prd/full-prd.md#REQ-012`
- `python/src/helperbot/data/eval_deck_pool.json` (from 4-004)

### Write (every file that will change)

- `evaluations/req-012-rc-vs-random/report.md` and `report.json` — committed acceptance evidence
- `python/tests/e2e/test_req_012_acceptance.py` — runs the eval; asserts win rate ≥ 95%

### Depends on

- 6-008 (have a candidate model)
- 4-003 (eval CLI)

## Acceptance Criteria

- [ ] Win rate ≥ 95% with 95% CI lower bound ≥ 92%
- [ ] Report committed
- [ ] Test marked `@pytest.mark.slow`

## Verification

```bash
cd python && uv run pytest tests/e2e/test_req_012_acceptance.py -v -m slow
```

Expected: passes.

## Notes

If the model fails, file refinement tasks for further training (longer run, larger model, more MCTS sims). Do NOT lower the threshold.
