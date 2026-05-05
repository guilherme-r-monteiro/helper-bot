---
id: 6-008
title: HUMAN CHECKPOINT — AlphaZero loop stable; promotions happening
status: backlog
phase: 6
prd-ref: REQ-004, REQ-017
created: 2026-05-05
updated: 2026-05-05
---

## Objective

End-of-Phase-6 human-validation checkpoint. Developer reviews the 1-hour stability run and confirms the system is producing the right shape of curves — value loss decreasing, policy entropy decreasing, eval win rate trending up.

## Context

### Read (required before starting)

- All Phase 6 task files
- `evaluations/phase-6-stability/report.md`
- The metrics JSONL from the 1-hour run

### Write (every file that will change)

- `docs/tasks/completed/6-008-CHECKPOINT-alphazero-stable.md` — append `## Sign-off`
- `docs/status.md` — phase to 7

### Depends on

- 6-001 .. 6-007

## Acceptance Criteria

- [ ] Developer plots metrics from `runs/<latest>/metrics.jsonl` and confirms expected curves
- [ ] At least one promotion event in the run
- [ ] Latest promoted checkpoint beats heuristic baseline by ≥ 30% (loose Phase 6 floor; REQ-013's 60% is targeted in Phase 10)
- [ ] Developer signs off in this file's `## Sign-off` section

## Verification

```bash
cd python && uv run helperbot evaluate --player-a checkpoint:runs/$(ls -1 runs/ | tail -1)/checkpoints/best --player-b heuristic --games 50
```

Expected: ≥ 30% win rate. Developer signs off.

## Notes

**Human checkpoint.**
