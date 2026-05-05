---
id: 2-006
title: HeuristicPolicy — hand-coded baseline (reaps, attacks, plays creatures)
status: backlog
phase: 2
prd-ref: REQ-005
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Ship a deterministic, hand-coded `HeuristicPolicy` that plays a competent baseline KeyForge game: chooses the house with the most playable cards, plays cheapest creatures first, reaps when no fight target offers good value, attacks high-value targets when amber is on them. REQ-005 acceptance: must beat random ≥ 95%.

## Context

### Read (required before starting)

- `python/src/helperbot/domain/policy.py` (from 2-002)
- `python/src/helperbot/domain/encoding/observation.py` (from 2-004)
- `docs/decisions/005-pure-terminal-reward.md` — heuristics belong here, NOT in the reward
- `docs/tech-stack/keyteki.md#gotchas` — prompt-driven action surface

### Write (every file that will change)

- `python/src/helperbot/infrastructure/policies/heuristic_policy.py` — rule-based action scorer; `select_action` returns the highest-scored legal action
- `python/src/helperbot/infrastructure/policies/_heuristic_rules.py` — pure scoring functions, one per concern (house pick, play, reap, fight, attack target)
- `python/tests/unit/infrastructure/policies/test_heuristic_policy.py` — unit tests on each rule; smoke test: heuristic vs random over 20 in-process games beats random > 80% of the time (preliminary; the 95% acceptance is in Phase 4)

### Depends on

- 2-002, 2-004

## Acceptance Criteria

- [ ] Policy is fully deterministic (same observation → same action; no internal random)
- [ ] Each rule is in its own pure function and unit-tested in isolation
- [ ] Smoke matchup beats random in > 80% of 20 games (looser than REQ-005's 95% — that's gated in Phase 4 with 200 games and the full eval harness)

## Verification

```bash
cd python && uv run pytest tests/unit/infrastructure/policies/test_heuristic_policy.py -v
```

Expected: all tests pass including the smoke matchup.

## Notes
