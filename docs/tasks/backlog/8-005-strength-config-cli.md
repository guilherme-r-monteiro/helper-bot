---
id: 8-005
title: Strength configuration — CLI surface, value object, and policy factory
status: backlog
phase: 8
prd-ref: REQ-021
created: 2026-05-06
updated: 2026-05-06
---

## Objective

Expose the strength tier system (REQ-021) as a first-class user-facing configuration: a `StrengthConfig` value object in domain, a `build_policy(strength, runtime)` factory in application, and `--strength <tier>` flags on every command that selects a policy (`evaluate`, `local-lobby`, future `live`). Per ADR-009 the tier set is `random`, `beginner`, `casual`, `intermediate`, `strong`, `expert`, `max`. The mapping from tier name to internal knobs (policy class, MCTS sims, temperature, ε-noise) is data, not code — defined in `python/configs/strength_tiers.yaml` and consumed identically by the Python CLI and by the Node-side bridges (after 7-001 ships the Node-readable copy in the bundle).

## Context

### Read (required before starting)

- `docs/decisions/009-search-time-game-model.md#strength-configuration` — tier table and intent
- `docs/prd/full-prd.md#REQ-021` — acceptance criteria
- `python/src/helperbot/domain/policy.py` — `Policy` protocol the factory returns
- `python/src/helperbot/infrastructure/cli/evaluate_cmd.py` — existing CLI that gains the new flag
- `python/src/helperbot/infrastructure/policies/random_policy.py` — backs the `random` tier
- `python/src/helperbot/infrastructure/policies/heuristic_policy.py` — backs the `beginner` tier
- `python/src/helperbot/infrastructure/policies/neural_policy.py` — backs the `casual` and `intermediate` tiers
- `python/src/helperbot/infrastructure/policies/mcts_policy_playtime.py` (from 6-009) — backs the `strong`, `expert`, `max` tiers

### Write (every file that will change)

- `python/src/helperbot/domain/strength.py` — `StrengthTier` `StrEnum` and `StrengthConfig` `@dataclass(frozen=True)` with fields `policy_class: str`, `simulations: int | None`, `temperature: float | None`, `epsilon_noise: float | None`, `ensemble_size: int | None`
- `python/configs/strength_tiers.yaml` — canonical tier-to-knobs mapping for the seven tiers
- `python/src/helperbot/application/factories/policy_factory.py` — `build_policy(tier: StrengthTier, runtime: PolicyRuntime) -> Policy`; `PolicyRuntime` carries the constructed `NeuralPolicy`, the engine-access port, the RNG
- `python/src/helperbot/infrastructure/cli/_strength_arg.py` — shared argparse fragment adding `--strength <tier>` (default: `intermediate` for evaluate; `casual` for local-lobby)
- `python/src/helperbot/infrastructure/cli/evaluate_cmd.py` — accepts `--strength`; passes through to `build_policy`
- `python/src/helperbot/infrastructure/cli/local_lobby_cmd.py` — accepts `--strength`; passes through
- `python/tests/unit/domain/test_strength.py` — the seven tiers are loadable from YAML, each maps to a non-empty config
- `python/tests/unit/application/test_policy_factory.py` — each tier returns a `Policy`-conformant object; the same tier produces the same `StrengthConfig` value object regardless of caller
- `python/tests/integration/test_strength_round_robin.py` — slow test: fixed-deck round-robin among the seven tiers, 200 games per pair; asserts each adjacent pair shows ≥ 60% win rate for the higher tier

### Depends on

- 6-009 (play-time MctsPolicy backs the upper three tiers)
- 4-003 (existing evaluate CLI to extend)
- 8-002 (local-lobby adapter to extend)

## Acceptance Criteria

- [ ] `helperbot evaluate --strength expert` runs without error and selects the play-time `MctsPolicy` per the YAML config
- [ ] `helperbot evaluate --strength wat` rejects with a clear error message naming the seven valid tiers
- [ ] `StrengthConfig` is `frozen=True`; the same tier loaded twice is equal by value
- [ ] The YAML config covers all seven tiers; missing-tier load is a hard error, not a silent default
- [ ] Round-robin acceptance test (slow): each adjacent tier pair shows higher tier ≥ 60% win rate over 200 games
- [ ] No CLI command silently defaults to a different tier than its argparse default — the argparse default is the documented default
- [ ] `python/configs/strength_tiers.yaml` is the *only* source of truth — no hardcoded sim counts or temperatures elsewhere in the code

## Verification

```bash
cd python && uv run pytest tests/unit/domain/test_strength.py tests/unit/application/test_policy_factory.py -v
```

Expected: passes.

```bash
cd python && uv run helperbot evaluate --strength expert --player-a checkpoint:runs/<id>/checkpoints/final --player-b random --games 10
```

Expected: completes and reports a win-rate; selected policy logged as `PlayTimeMctsPolicy(simulations=200, ensemble_size=4)` per the YAML default.

```bash
cd python && uv run pytest tests/integration/test_strength_round_robin.py -v -m slow
```

Expected: all six adjacent-tier pairs pass the ≥ 60% gate.

## Notes
