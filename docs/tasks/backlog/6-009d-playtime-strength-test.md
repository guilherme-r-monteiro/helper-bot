---
id: 6-009d
title: PlayTimeMctsPolicy strength test — 50 games vs NeuralPolicy on gpu-host
status: backlog
phase: 6
prd-ref: REQ-004, REQ-021
created: 2026-05-09
updated: 2026-05-09
---

## Objective

Verify that `PlayTimeMctsPolicy` (from 6-009c) actually beats the bare `NeuralPolicy`
baseline by a measurable margin under a realistic ensemble + simulation budget. This
closes the original 6-009 strength acceptance bar (REQ-004) and validates that the
sampler + scrubber + ensemble MCTS pipeline gains strength rather than just adding
overhead. Runs on gpu-host (RTX 4000 Ada) — local RTX 3050 is undersized.

## Context

### Read (required before starting)

- `docs/decisions/009-search-time-game-model.md#strength-tiers` — REQ-021 mapping of
  strength tiers to (simulations, ensemble) pairs
- `python/src/helperbot/infrastructure/policies/mcts_policy_playtime.py` (from 6-009c)
- `python/src/helperbot/infrastructure/policies/neural_policy.py` — baseline opponent
- `evaluations/req-005-heuristic-vs-random/report.md` — example evaluation report layout

### Write (every file that will change)

- `python/tests/integration/infrastructure/policies/test_playtime_mcts_strength.py` —
  slow integration: 50 games at fixed deck pairing and rotating seeds; logs per-game
  outcome and a summary report
- `evaluations/phase-6-playtime-strength/report.md` — manually-curated summary written
  after the run completes (win rate, latency budget, sampling determinism check)
- `evaluations/phase-6-playtime-strength/report.json` — machine-readable run output
  (per-game seed, winner, duration, simulations used, ensemble used)

### Depends on

- 6-009c: PlayTimeMctsPolicy implementation

## Acceptance Criteria

- [ ] `PlayTimeMctsPolicy(simulations=200, ensemble_size=4)` wins ≥ 28 / 50 games
      against `NeuralPolicy` at fixed deck pairing (≥ 5pp advantage at the 56 % bar
      with the test's seeds, derived from the original 6-009 spec).
- [ ] Average per-action wall time on gpu-host RTX 4000 Ada is recorded and
      documented; no individual action exceeds 5 s.
- [ ] Sampling determinism check: rerunning the same `sampler_seed` produces the
      identical action selection on the first 10 actions of game 0.
- [ ] `evaluations/phase-6-playtime-strength/report.md` contains: win rate, mean
      action latency, p99 action latency, ensemble + simulation settings used, and
      a brief note on observed failure modes (if any).

## Verification

(Run on **gpu-host** over vpn0; do not run locally.)

```bash
ssh gpu-host 'cd helper-bot/python && uv run pytest \
  tests/integration/infrastructure/policies/test_playtime_mcts_strength.py \
  -v -m slow --no-cov'
```

Expected: passes within ~1–2 hours wall time; test writes the report artifacts.

```bash
ssh gpu-host 'cat helper-bot/evaluations/phase-6-playtime-strength/report.json' | jq '.win_rate'
```

Expected: ≥ 0.56.

## Notes

- Run on gpu-host per project memory `project_training_target.md`. Local RTX 3050
  is for development.
- Smoke first: `simulations=20, ensemble_size=2` for a 2-game dry-run before committing
  the full 50-game soak — catches plumbing issues cheaply.
- If the 5pp bar fails by a small margin, document in the report and decide whether to
  (a) increase `simulations` / `ensemble_size`, (b) revisit value-network quality, or
  (c) re-evaluate the bar against current network strength. Do NOT silently lower the
  bar — write an ADR if the bar needs to change.
