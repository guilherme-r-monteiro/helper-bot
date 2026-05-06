---
id: 4-006
title: Enrich engine observation so HeuristicPolicy can beat random
status: backlog
phase: 4
prd-ref: REQ-005
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Extend the in-process bridge's compact state summary with the signals `HeuristicPolicy` needs to play a competent KeyForge game: per-player in-play creature lists (with house, power, ability hints), opponent amber on creatures, and a "is this card legal to play right now" flag computed from the active house and the prompt. Without these signals the heuristic spam-clicks off-house cards and loses 20/20 to random in the smoke driver shipped in 2-006. This task is the prerequisite for `4-004`'s 200-game ≥ 95% acceptance gate of REQ-005.

## Context

### Read (required before starting)

- `docs/prd/full-prd.md#REQ-005` — the 95% vs random acceptance
- `node/src/bridge/in-process-engine.js` — current compact state shape (already enriched with `card.house` and `cardType` per click action in 2-006)
- `python/src/helperbot/infrastructure/policies/heuristic_policy.py` — current scorer; reads `observation.engine_view.players[*].activeHouse`
- `python/src/helperbot/infrastructure/policies/_heuristic_rules.py` — per-action scoring rules
- `python/tests/integration/infrastructure/test_heuristic_vs_random.py` — currently `pytest.skip`-marked; this task unskips it
- `docs/status.md` "Investigation Summary" (2026-05-05) — root-cause trace from 2-006

### Write (every file that will change)

- `node/src/bridge/in-process-engine.js` — extend the per-player state slice with `inPlay` (list of `{uuid, cardId, house, power, hasAmber, exhausted}`), `opponentAmber` (sum across opponent in-play creatures), and add `playable: true|false` on each `click_card` action by checking `card.controller === activePlayer && (card.house === activeHouse || card.location !== 'hand')` plus the current prompt's filter
- `python/src/helperbot/infrastructure/policies/_heuristic_rules.py` — new pure rules: `score_reap`, `score_fight_amber_target`, `score_play_creature_over_artifact`; raise the on-house play score only when `playable` is true
- `python/src/helperbot/infrastructure/policies/heuristic_policy.py` — feed the new signals into the scorer; tighten action selection so off-house hand clicks are never chosen unless they are the only legal option
- `python/tests/unit/infrastructure/policies/test_heuristic_policy.py` — extend with rule-level tests for each new signal
- `python/tests/integration/infrastructure/test_heuristic_vs_random.py` — remove the `pytestmark = pytest.mark.skip(...)` once the 20-game smoke driver passes ≥ 80%

### Depends on

- 2-006: HeuristicPolicy baseline must exist before it can be enriched.
- 4-001..4-003: eval harness scaffolding so the integration smoke test is exercised in the same way as the formal 4-004 acceptance.

## Acceptance Criteria

- [ ] Each new field (`inPlay`, `opponentAmber`, per-action `playable`) is documented in a comment block at the top of `node/src/bridge/in-process-engine.js` listing field, type, and source
- [ ] `_heuristic_rules.py` rule functions referencing the new fields are pure (no I/O, no global state) and have one focused unit test each
- [ ] `tests/integration/infrastructure/test_heuristic_vs_random.py` is no longer `skip`-marked and passes with heuristic win rate > 80% over 20 games
- [ ] `helperbot.infrastructure.policies` line coverage stays at 100%

## Verification

```bash
cd python && uv run pytest tests/unit/infrastructure/policies/test_heuristic_policy.py -v --cov=helperbot.infrastructure.policies --cov-report=term-missing
```

Expected: all unit tests pass; coverage is 100%.

```bash
cd python && uv run pytest tests/integration/infrastructure/test_heuristic_vs_random.py -v
```

Expected: 1 test passes (no skipped); win rate printed > 80%.

```bash
cd node && npm test
```

Expected: bridge tests still pass after the state-shape extension.

## Notes

This task exists because the 2-006 smoke matchup acceptance was deferred — the heuristic baseline is sound at the rule level but starves on the current observation. Once 4-006 ships, 4-004 should be unblocked to run the formal 200-game REQ-005 acceptance.
