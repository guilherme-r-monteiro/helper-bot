---
id: 6-005
title: Eval-gated network promotion (KataGo-style)
status: backlog
phase: 6
prd-ref: REQ-004
created: 2026-05-05
updated: 2026-05-05
---

## Objective

After every L training steps, evaluate the new checkpoint against the current self-play network and the heuristic baseline. Promote the new checkpoint as the self-play network only if it wins by a configurable margin. Otherwise, keep the old one. Per ADR-004.

## Context

### Read (required before starting)

- `docs/decisions/004-continuous-interleaved-selfplay.md`
- `python/src/helperbot/application/usecases/evaluate_bot.py` (from 4-001)

### Write (every file that will change)

- `python/src/helperbot/application/usecases/train_policy.py` — add periodic eval + promotion logic
- `python/src/helperbot/application/usecases/_promotion.py` — pure function `should_promote(eval_report, threshold) -> bool`
- `python/tests/unit/application/test_promotion.py` — unit tests on edge cases

### Depends on

- 4-001, 6-004

## Acceptance Criteria

- [ ] Promotion threshold (e.g. 55% over 100 games) is configurable
- [ ] On promotion, workers reload the new network at the start of their next game (no in-game swap)
- [ ] Promotion events are emitted to the metrics sink with timestamp + win rate

## Verification

```bash
cd python && uv run pytest tests/unit/application/test_promotion.py -v
```

Expected: tests pass.

## Notes
