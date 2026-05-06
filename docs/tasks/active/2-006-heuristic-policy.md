---
id: 2-006
title: HeuristicPolicy — hand-coded baseline (reaps, attacks, plays creatures)
status: active
phase: 2
prd-ref: REQ-005
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Ship a deterministic, hand-coded `HeuristicPolicy` that scores legal actions using small pure rule functions (house preference, on-house play, sub-prompt continuation, off-house demotion, end-turn fallback). REQ-005's 95%-vs-random acceptance is gated in Phase 4 (`4-004`) once the eval harness exists; the prerequisite engine-state enrichment work is `4-006`. This task ships the policy and unit-tests its rules in isolation; matchup gating happens later.

## Context

### Read (required before starting)

- `python/src/helperbot/domain/policy.py` (from 2-002)
- `python/src/helperbot/domain/encoding/observation.py` (from 2-004)
- `docs/decisions/005-pure-terminal-reward.md` — heuristics belong here, NOT in the reward
- `docs/tech-stack/keyteki.md#gotchas` — prompt-driven action surface

### Write (every file that will change)

- `python/src/helperbot/infrastructure/policies/heuristic_policy.py` — rule-based action scorer; `select_action` returns the highest-scored legal action
- `python/src/helperbot/infrastructure/policies/_heuristic_rules.py` — pure scoring functions, one per concern (house pick, play, sub-prompt continuation, off-house demotion, end turn)
- `python/tests/unit/infrastructure/policies/test_heuristic_policy.py` — unit tests on each rule and on `HeuristicPolicy.select_action`
- `node/src/bridge/in-process-engine.js` — enrich each `click_card` action with the card's effective `house` and `cardType` so any policy can score on/off-house plays without needing a richer state observation
- `python/tests/integration/infrastructure/test_heuristic_vs_random.py` — present but `pytest.skip`-marked, deferring matchup acceptance to `4-004` once `4-006` lands

### Depends on

- 2-002, 2-004

## Acceptance Criteria

- [ ] `HeuristicPolicy` is fully deterministic (same observation + same legal_actions → same chosen action; no internal random)
- [ ] Each rule is a pure function in `_heuristic_rules.py` and is unit-tested in isolation
- [ ] `HeuristicPolicy.select_action` raises `IllegalActionError` on empty `legal_actions`
- [ ] 100% line coverage on `_heuristic_rules.py` and `heuristic_policy.py`
- [ ] Smoke matchup acceptance (≥ 95% vs random over 200 games) is **explicitly deferred** to `4-004`, which depends on `4-006` (engine observation enrichment); the smoke test file exists but is skipped with a reason that links to `4-006`

## Verification

```bash
cd python && uv run pytest -m "not slow" -v
```

Expected: all unit and non-slow integration tests pass; the `test_heuristic_vs_random` integration smoke test is collected and reported as `SKIPPED` with a reason linking to `docs/tasks/backlog/4-006-enrich-observation-for-heuristic.md`; project-wide coverage gate (`--cov-fail-under=80`) holds.

```bash
cd python && uv run ruff check . && uv run ruff format --check . && uv run mypy src && uv run lint-imports
```

Expected: zero issues across lint, format, type-check, and architectural import contracts.

```bash
cd node && npm test
```

Expected: all bridge tests pass after the `house` / `cardType` enrichment of `click_card` actions.

## Notes

The smoke-matchup integration test was originally scoped for this task with an 80% win-rate floor. During implementation it became clear the heuristic loses 20/20 against random because the engine's compact state summary does not yet expose which cards are *playable right now* (active-house gating, in-play creature lists, opponent amber). Without that, "play more cards per turn" devolves into spam-clicking, which random does more of. The fix is real engine observation enrichment (tracked as `4-006`), and the matchup gate then lives at `4-004` where the 200-game eval harness runs the formal REQ-005 acceptance. See `docs/status.md` "Investigation Summary" for the trace details and the rules already shipped here.

## Review Failure

Acceptance Criterion #4 (`100% line coverage on _heuristic_rules.py and heuristic_policy.py`) is not satisfied. The other ACs pass: deterministic behaviour, pure per-rule functions with isolated unit tests, `IllegalActionError` on empty `legal_actions`, and the smoke matchup test is collected-and-skipped with a reason that links to `4-006` and `4-004`. The three Verification commands (pytest, ruff/format/mypy/lint-imports, npm test) all succeed in their as-written form because the project's `pyproject.toml` coverage scope is restricted to `helperbot.domain` + `helperbot.application` (so the infrastructure gap is not surfaced by the project-wide gate). However, AC #4 is explicit about these two files, and isolating coverage to them shows real uncovered branches.

### Failing check: per-file 100% coverage on policy module

Command (run with `addopts` overridden so coverage is scoped to the two files named in AC #4):

```bash
cd python && uv run pytest tests/unit/infrastructure/policies/test_heuristic_policy.py \
  --cov=helperbot.infrastructure.policies._heuristic_rules \
  --cov=helperbot.infrastructure.policies.heuristic_policy \
  --cov-report=term-missing --no-cov-on-fail --override-ini="addopts="
```

Actual output (tail):

```
tests/unit/infrastructure/policies/test_heuristic_policy.py ............ [ 85%]
..                                                                       [100%]

================================ tests coverage ================================
Name                                                        Stmts   Miss Branch BrPart  Cover   Missing
-------------------------------------------------------------------------------------------------------
src/helperbot/infrastructure/policies/_heuristic_rules.py      83      8     44      8    87%   44, 55, 63, 71, 99, 105, 117, 141
src/helperbot/infrastructure/policies/heuristic_policy.py      33      6     18      2    73%   46-50, 54
-------------------------------------------------------------------------------------------------------
TOTAL                                                         116     14     62     10    83%
Required test coverage of 80.0% reached. Total coverage: 83.15%
============================== 14 passed in 0.07s ==============================
```

### Concretely missing lines

- `_heuristic_rules.py`
  - Line 44: `score_keep_hand` early-return when `action.kind is not MENU_BUTTON`
  - Line 55: `score_start_game` early-return when `action.kind is not MENU_BUTTON`
  - Line 63: `score_house_pick` early-return when `action.kind is not MENU_BUTTON`
  - Line 71: `score_end_turn` early-return when `action.kind is not MENU_BUTTON`
  - Line 99: `score_card_click` "play area" branch when `active_house` is set and the card is off-house
  - Line 105: `score_play_prompt` early-return when `action.kind is not MENU_BUTTON`
  - Line 117: `score_play_prompt` final `return None` for unrecognised menu text
  - Line 141: `_text_lower` non-string-text fallback (`text = str(text)`)
- `heuristic_policy.py`
  - Lines 46-50: `_infer_active_house` walks `view["players"]` and returns the active player's `activeHouse`
  - Line 54: `_infer_active_house` returns the first action-payload `house` when no active player is published

### Required to clear review

Add unit tests in `python/tests/unit/infrastructure/policies/test_heuristic_policy.py` that exercise:

1. Each scoring function with a non-`MENU_BUTTON` action (e.g. `CARD_CLICKED`) so each early-return on lines 44 / 55 / 63 / 71 / 105 is hit.
2. `score_card_click` with `active_house` set, `location == "play area"`, and an off-house card to hit line 99.
3. `score_play_prompt` with a `MENU_BUTTON` whose text is none of the listed prompts to hit line 117.
4. A `MENU_BUTTON` action whose payload `text` is a non-string (e.g. an `int`) to exercise line 141.
5. `_infer_active_house` with a `GameState` whose `engine_view` contains a matching player with `activeHouse` set (covers lines 46-50), and one whose `players` list is missing/empty so the loop falls through to action-payload inference (covers line 54).

The other Verification commands (full pytest non-slow suite, ruff / format / mypy / lint-imports, `node && npm test`) all pass; only AC #4 is failing.
