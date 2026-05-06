---
id: 4-006
title: Enrich engine observation so HeuristicPolicy can beat random
status: backlog
phase: 4
prd-ref: REQ-005
created: 2026-05-05
updated: 2026-05-05
references:
  - crucibot/src/keyforge/PlannedMove.java#rateMove (1168-1189) — linear scorer to port
  - crucibot/src/keyforge/PlannedMove.java#evaluateBestMoves (856-886) — move category taxonomy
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
- `python/src/helperbot/infrastructure/policies/_heuristic_rules.py` — new pure rules: `score_reap`, `score_fight_amber_target`, `score_play_creature_over_artifact`; raise the on-house play score only when `playable` is true. Replace the click-level scoring with a decision-level linear scorer modelled on crucibot's `rateMove()` (see Notes → Reference scorer below)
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
cd python && uv run pytest -o "addopts=" tests/unit/infrastructure/policies/ --cov=helperbot.infrastructure.policies --cov-report=term-missing --cov-fail-under=100
cd python && uv run pytest tests/integration/infrastructure/test_heuristic_vs_random.py -v --no-cov
cd python && uv run pytest -m "not slow"
cd python && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run lint-imports
cd node && npm test
```

Expected: all five invocations return exit code 0. The first command enforces 100% line coverage on `helperbot.infrastructure.policies`; the second runs the unskipped 20-game smoke matchup (heuristic must win > 80%); the third gates project-wide coverage; the fourth enforces lint/format/types/layer rules; the last keeps the Node bridge tests passing.

## Notes

This task exists because the 2-006 smoke matchup acceptance was deferred — the heuristic baseline is sound at the rule level but starves on the current observation. Once 4-006 ships, 4-004 should be unblocked to run the formal 200-game REQ-005 acceptance.

### Reference scorer (crucibot, observation-only — do not vendor code)

The independent symbolic-AI bot `crucibot/` (Java, abandoned prototype, read-only in this repo) ships a hand-tuned linear scorer in `PlannedMove.rateMove()` that operates at exactly the decision level we need. It is the most useful prior art for the rule rewrite this task performs. Treat it as a starting weight set; do not copy code, do not introduce a Java dependency, and do not import its mutable-state design.

Decision categories crucibot enumerates per turn (`evaluateBestMoves`, lines 856-886):

- For cards in `hand`: `play`, `discard`, `ignore`
- For cards in `playarea`: `reap`, `fight`, `action`, `ignore`, `stunned` (special-case)

Linear evaluator (`rateMove`, lines 1168-1189) — to be ported into `_heuristic_rules.py` as the new `score_decision(decision, state_delta) -> float` once `inPlay` / `opponentAmber` / `playable` are surfaced:

```
rate = amberGained
     + 0.5  * amberCaptured
     + 0.7  * potentialAmber
     + 0.4  * amber
     - 0.2  * chainGained
     + destroyMod * enemiesDestroyed         # destroyMod = 0.8 if opponent can forge next turn else 0.4
     - 0.6  * friendsDestroyed
     - 0.3  * enemyPotentialAmberNextTurn    # skipped when current move is `fight`
     - 0.18 * enemyCreaturesInPlay
     + (1 - 0.1 * toGoal) - (1 - 0.2 * enemyToGoal)
     + (selectedCard isCreature ? 1 : 0)
     + 0.3  * cardsToDraw
     + 0.6  * upgradesAttached
```

Mapping to our domain:

| crucibot field | helper-bot source after this task |
|---|---|
| `amber`, `enemyAmber` | `observation.engine_view.players[*].stats.amber` |
| `amberGained` | delta of bot amber pre/post action (computed in scorer) |
| `amberCaptured` | sum of `hasAmber` flags on opponent creatures destroyed by this action |
| `potentialAmber` | sum of `amber` on bot creatures already in play (reap candidates) |
| `chainGained` | delta of bot `chains` |
| `enemiesDestroyed` / `friendsDestroyed` | from action-effect resolution (engine post-state) |
| `enemyPotentialAmberNextTurn` | sum of `amber` on opponent ready creatures — needs `inPlay[*].ready` |
| `enemyCreaturesInPlay` | `len(inPlay[opponent])` |
| `toGoal` / `enemyToGoal` | `keyCost - amber` per side, clamped at 0 |
| `cardsToDraw` | bot hand size delta |
| `upgradesAttached` | upgrades attached this action (already in engine event stream) |

Constraints when porting:

- **Pure functions only.** Each weighted term lives in its own pure rule (`score_amber_gain`, `score_friends_destroyed`, …) so they can be unit-tested in isolation, matching the existing `_heuristic_rules.py` style. Do not replicate crucibot's 1,255-line `PlannedMove` god-class.
- **Re-tune, don't trust the literals.** Crucibot's weights are hand-picked against an unspecified opponent; treat them as initialization, then validate via the 4-004 200-game evaluation. If 4-004 fails, re-tune (do not lower the REQ-005 threshold).
- **Skip the depth-20 DFS.** Crucibot's `setBestPathToGoal` recurses up to depth 20; our policy stays 1-ply (highest-rated single decision) so it remains deterministic, fast, and trivially swappable for the learned policy in Phase 3+. Multi-ply search is out of scope unless a separate ADR introduces it.

## Review Failure

Date: 2026-05-05

### Failing command

```bash
cd python && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run lint-imports
```

**Exit code:** 1

**Actual output:**

```
F401 [*] `pathlib.Path` imported but unused
 --> tests/integration/infrastructure/test_req_005_acceptance.py:5:21

TC005 [*] Found empty type-checking block
  --> tests/integration/infrastructure/test_req_005_acceptance.py:19:5

Found 2 errors.
[*] 2 fixable with the `--fix` option.
```

**Root cause:** `python/tests/integration/infrastructure/test_req_005_acceptance.py` has two ruff violations — an unused `pathlib.Path` import (F401) and an empty `TYPE_CHECKING` block (TC005). Both are auto-fixable. Remove the unused import and delete the empty `if TYPE_CHECKING: pass` block.

### Commands that passed

1. `cd python && uv run pytest -o "addopts=" tests/unit/infrastructure/policies/ --cov=helperbot.infrastructure.policies --cov-report=term-missing --cov-fail-under=100` — PASS (74 passed, 100 overage)
2. `cd python && uv run pytest tests/integration/infrastructure/test_heuristic_vs_random.py -v --no-cov` — PASS (1 passed, smoke matchup unskipped)
3. `cd python && uv run pytest -m "not slow"` — PASS (320 passed, 97.76 overage)
5. `cd node && npm test` — PASS (43/43 tests)
