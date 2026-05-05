---
id: 5-007
title: REQ-008 reproducibility validation — same-seed-same-result test
status: backlog
phase: 5
prd-ref: REQ-008
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Concrete REQ-008 acceptance: two independent runs of `train.smoke.yaml` with the same seed on the same git revision produce checkpoints whose evaluation win-rate against random differs by ≤ 2 percentage points over 200 games.

## Context

### Read (required before starting)

- `docs/prd/full-prd.md#REQ-008`
- `python/src/helperbot/application/usecases/train_policy.py` (from 5-006)
- `docs/tech-stack/pytorch.md#reproducibility-recipe`

### Write (every file that will change)

- `python/tests/e2e/test_reproducibility.py` — runs `train --seed 42` twice; evaluates both checkpoints against random over 200 games; asserts win-rate diff ≤ 2pp
- `docs/decisions/008-reproducibility-tolerance.md` — ADR documenting the 2pp tolerance band (numerical drift across CUDA versions is real; 0pp is unrealistic)

### Depends on

- 5-006

## Acceptance Criteria

- [ ] Two same-seed runs produce checkpoints with eval-win-rate diff ≤ 2pp
- [ ] If the diff exceeds tolerance, the test fails with a clear message naming both run IDs
- [ ] ADR explains the tolerance band

## Verification

```bash
cd python && uv run pytest tests/e2e/test_reproducibility.py -v -m slow
```

Expected: passes.

## Notes
