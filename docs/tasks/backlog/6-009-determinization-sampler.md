---
id: 6-009
title: Determinization sampler — hidden-info MCTS for play-time (split into 6-009a/b/c/d)
status: split
phase: 6
prd-ref: REQ-004, REQ-021
created: 2026-05-06
updated: 2026-05-09
---

> **2026-05-09:** Split into four sub-tasks because the original spec assumed a port
> architecture that diverged from the actual 6-001/6-002 implementation, and the
> integration path between sampler and MCTS is non-trivial. Sub-tasks:
>
> - **6-009a** (completed) — pure-Python determinization sampler + 17 unit tests.
> - **6-009b** — blob determinization scrubber: install a sample into a snapshot.
> - **6-009c** — PlayTimeMctsPolicy + non-cheating runtime audit.
> - **6-009d** — 50-game strength test on gpu-host.
>
> The acceptance criteria below are preserved as the umbrella spec. Each sub-task
> references the relevant subset.


## Objective

Implement the play-time variant of `MctsPolicy` per ADR-009. The play-time variant differs from the self-play variant in one specific way: it has no access to the opponent's hidden information (hand, deck order, undrawn cards) and must operate over **determinizations** — sampled plausible hidden-state realizations consistent with the observation history. K independent MCTS searches are run over K samples and visit counts are averaged. This is the load-bearing component for the `strong` / `expert` / `max` strength tiers (REQ-021) when a human is the opponent.

## Context

### Read (required before starting)

- `docs/decisions/009-search-time-game-model.md` — perfect-info vs determinized search boundary
- `docs/architecture/README.md#search-time-game-model` — design summary
- `python/src/helperbot/infrastructure/policies/mcts/_search.py` (from 6-001) — the venue-neutral search this consumes
- `python/src/helperbot/infrastructure/policies/mcts_policy.py` (from 6-002) — the self-play variant; this task adds a sibling, not a refactor
- `python/src/helperbot/domain/state.py` — `GameState` and observation types
- `python/src/helperbot/domain/policy.py` — `Policy` protocol the new class implements

### Write (every file that will change)

- `python/src/helperbot/domain/ports/determinized_engine_access.py` — new port `IDeterminizedEngineAccess` exposing only observation-consistent sampling, never raw hidden state
- `python/src/helperbot/infrastructure/policies/_determinization.py` — sampler: given an observation history, draw a plausible hidden state (opponent hand subset from unseen cards, deck order from remaining)
- `python/src/helperbot/infrastructure/policies/mcts_policy_playtime.py` — `PlayTimeMctsPolicy(net, simulations, c_puct, ensemble_size)`; constructor accepts `IDeterminizedEngineAccess`, **does not accept** `IPerfectInfoEngineAccess`; runs `ensemble_size` searches over `ensemble_size` samples and averages visits
- `python/tests/unit/infrastructure/policies/test_determinization.py` — sampler produces only observation-consistent states; asserts no card the bot has not seen appears as "definitely in opponent's hand"
- `python/tests/integration/infrastructure/policies/test_playtime_mcts_no_cheating.py` — the non-cheating audit (REQ-004 acceptance): asserts `PlayTimeMctsPolicy.select_action` reads no opponent-hidden field from any observation it was given
- `python/tests/integration/infrastructure/policies/test_playtime_mcts_strength.py` — `PlayTimeMctsPolicy(simulations=200)` beats `NeuralPolicy` by a measurable margin in head-to-head over 50 games

### Depends on

- 6-001, 6-002, 5-002

## Acceptance Criteria

- [ ] `IDeterminizedEngineAccess` is defined in `domain/ports/`; `IPerfectInfoEngineAccess` is not importable from this module's package — verified by `import-linter` contract
- [ ] Given an observation history with K cards seen, the sampler never assigns any of those K cards to a "still in deck" or "in opponent hand" position
- [ ] Given the same observation history and the same RNG seed, the sampler produces the same sample (determinism for reproducibility)
- [ ] `PlayTimeMctsPolicy(simulations=200, ensemble_size=4)` beats `NeuralPolicy` by ≥ 5pp over 50 games at fixed deck pairing
- [ ] The non-cheating audit test passes: a captured trace of `PlayTimeMctsPolicy.select_action` reads zero opponent-hidden fields from its inputs
- [ ] No PyTorch import inside `_determinization.py` (sampler is pure Python / numpy)

## Verification

```bash
cd python && uv run pytest tests/unit/infrastructure/policies/test_determinization.py -v
```

Expected: passes.

```bash
cd python && uv run pytest tests/integration/infrastructure/policies/test_playtime_mcts_no_cheating.py -v
```

Expected: passes — non-cheating audit green.

```bash
cd python && uv run pytest tests/integration/infrastructure/policies/test_playtime_mcts_strength.py -v -m slow
```

Expected: passes — strength advantage over `NeuralPolicy` confirmed.

```bash
cd python && uv run lint-imports
```

Expected: passes — `_determinization` cannot reach `IPerfectInfoEngineAccess`; perfect-info self-play and play-time MCTS modules are isolated.

## Notes
