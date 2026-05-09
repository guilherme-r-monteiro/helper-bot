---
id: 6-009c
title: PlayTimeMctsPolicy — ensemble MCTS over determinizations + non-cheating audit
status: backlog
phase: 6
prd-ref: REQ-004, REQ-021
created: 2026-05-09
updated: 2026-05-09
---

## Objective

Wire the determinization sampler (6-009a) and blob scrubber (6-009b) into a
`PlayTimeMctsPolicy` that runs `ensemble_size` MCTS searches over `ensemble_size`
sampled hidden states and averages visit counts. Add a runtime non-cheating audit
that traces opponent-hidden field reads through the `select_action` call. This is the
load-bearing component for the `strong` / `expert` / `max` strength tiers (REQ-021)
when a human is the opponent.

## Context

### Read (required before starting)

- `docs/decisions/009-search-time-game-model.md` — perfect-info vs determinized search
- `python/src/helperbot/infrastructure/policies/mcts_policy.py` — self-play variant
  (the sibling this task adds; do not refactor)
- `python/src/helperbot/infrastructure/policies/_determinization.py` — sampler API
- `python/src/helperbot/infrastructure/policies/_determinization_bridge.py` (from 6-009b)
  — scrub_snapshot wrapper
- `python/src/helperbot/domain/policy.py` — `Policy` protocol + `MctsVisits`

### Write (every file that will change)

- `python/src/helperbot/infrastructure/policies/mcts_policy_playtime.py` —
  `PlayTimeMctsPolicy(net, simulations, c_puct, ensemble_size, engine, sampler_seed)`;
  constructor wires sampler + scrubber + existing MCTS run
- `python/src/helperbot/infrastructure/policies/_observation_constraints.py` — projects
  an `Observation` history into `PlayerConstraints` (includes tracking which cards the
  bot has seen across the action history)
- `python/tests/unit/infrastructure/policies/test_observation_constraints.py` — unit
  tests for the projection (counts match observed sizes; known cards are observed plays)
- `python/tests/integration/infrastructure/policies/test_playtime_mcts_no_cheating.py` —
  runtime audit: pass `select_action` an observation whose opponent-hidden fields are
  tagged proxy objects that record reads; assert zero reads after `select_action` returns
- `python/tests/integration/infrastructure/policies/test_playtime_mcts_smoke.py` —
  smoke: `PlayTimeMctsPolicy(simulations=20, ensemble_size=2)` plays 5 actions on a real
  game without throwing

### Depends on

- 6-009a: determinization sampler
- 6-009b: blob scrubber
- 6-001: MCTS implementation
- 6-002: MctsPolicy (sibling — provides reusable `run_simulations` / `materialize_root`)

## Acceptance Criteria

- [ ] Given a fresh game and an observation history, `PlayTimeMctsPolicy.select_action`
      returns an `Action` from `legal_actions` and a `MctsVisits` whose total visit count
      equals `simulations × ensemble_size`.
- [ ] Given the same `sampler_seed`, two `PlayTimeMctsPolicy` instances on identical
      games produce identical action selections (determinism).
- [ ] The non-cheating audit test passes: opponent-hidden fields on the input
      observation report zero attribute reads after `select_action` returns. (Audit
      uses a `_TaintedMapping` proxy that increments a counter on `__getitem__`.)
- [ ] Smoke test: 5 consecutive `select_action` calls on a real game complete without
      throwing and respect `legal_actions` membership.
- [ ] No PyTorch import in `_observation_constraints.py` (sampler / projection layer is
      pure Python; only the policy module touches torch).

## Verification

```bash
cd python && uv run pytest tests/unit/infrastructure/policies/test_observation_constraints.py -v --no-cov
```

Expected: all unit tests pass.

```bash
cd python && uv run pytest tests/integration/infrastructure/policies/test_playtime_mcts_no_cheating.py -v --no-cov
```

Expected: non-cheating audit green; zero opponent-hidden-field reads recorded.

```bash
cd python && uv run pytest tests/integration/infrastructure/policies/test_playtime_mcts_smoke.py -v --no-cov -m slow
```

Expected: smoke test passes.

```bash
cd python && uv run lint-imports
```

Expected: contracts kept.

## Notes

The non-cheating audit pattern: the test wraps the input `Observation` such that any
`engine_view` access to a "hidden" field on the opponent slot increments a counter. After
`select_action`, the counter must be zero. Hidden fields include opponent's `hand`
contents, `deck` contents, `archives` contents, `purged` contents — but NOT
`handSize`/`deckSize`/etc., and NOT `inPlay` (those are public).

The full strength comparison test (50 games vs `NeuralPolicy`) is split out as 6-009d
because it requires GPU-class compute and best runs on gpu-host.
