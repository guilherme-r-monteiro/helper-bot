---
id: 6-010
title: Heuristic-teacher training mode — network-vs-heuristic warm-start for 6-007
status: backlog
phase: 6
prd-ref: REQ-004
created: 2026-05-10
updated: 2026-05-10
---

## Objective

Add a `self_play_opponent: self | heuristic` training-config knob and
implement the network-vs-heuristic episode mode. With random network
init, pure self-play stalemates indefinitely and no episode completes
inside the 1-hour 6-007 soak. Using `HeuristicPolicy` as the opponent
during early training makes games terminate naturally (~200 moves vs
the 5000-step cap), unblocking the 6-007 acceptance bar and giving the
network a meaningful learning signal from move 1. See ADR-013 for the
methodology decision and the trade-offs it accepts.

## Context

### Read (required before starting)

- `docs/decisions/013-heuristic-teacher-warm-start.md` — full
  rationale, alternatives, and success metrics for this mode.
- `docs/prd/full-prd.md#REQ-004` — AlphaZero self-play requirement
  (still satisfied; see ADR-013 §Rationale point 2).
- `docs/prd/full-prd.md#REQ-005` — Heuristic baseline (the opponent
  side reuses this).
- `python/src/helperbot/infrastructure/training/_worker.py` — current
  self-play episode loop (`_play_episode`, `run_one_episode`,
  `worker_main`). Single-policy assumption lives at lines ~71, 187,
  243, 251 (the `policy.select_action` call and the sample-emission
  block).
- `python/src/helperbot/infrastructure/policies/heuristic_policy.py`
  — fixed, deterministic opponent. Already implements `select_action`.
- `python/src/helperbot/infrastructure/cli/train_cmd.py` — config
  resolution; `_resolve_data_collector("heuristic", seed)` already
  returns a HeuristicPolicy (used today as `eval_opponent`).
- `python/configs/train.alphazero.1h-stability.yaml` — 6-007 config.

### Write (every file that will change)

- `python/src/helperbot/infrastructure/training/_worker.py` — accept
  `opponent_policy_factory: Callable[[], Policy] | None` in
  `_WorkerArgs` and `run_one_episode`; instantiate the opponent
  alongside the network policy when factory is set; pass both into
  `_play_episode` along with a `training_side` (player1/player2 that
  alternates per game); dispatch `select_action` by active player;
  emit `_PendingSample` only when `active_player == training_side`.
- `python/src/helperbot/infrastructure/cli/train_cmd.py` — parse
  `self_play_opponent: str` from the train config; if `"heuristic"`,
  pass a `HeuristicPolicy` factory to workers; if `"self"` (default),
  pass `None` (no behaviour change).
- `python/src/helperbot/application/usecases/train_policy.py` —
  thread `opponent_policy_factory` through `TrainPolicy` to the worker
  spawn call. Add a `self_play_opponent` field to `TrainConfig` so it
  survives checkpoint/resume.
- `python/configs/train.alphazero.1h-stability.yaml` — add
  `self_play_opponent: heuristic`.
- `python/tests/unit/infrastructure/training/test_play_episode_opponent.py`
  — new unit test: mixed-mode `_play_episode` produces samples only
  for training-side moves; seat alternation works across games;
  default (no opponent factory) is bit-identical to current behaviour.
- `python/tests/integration/infrastructure/training/test_heuristic_teacher_smoke.py`
  — short integration run with `self_play_opponent: heuristic` on the
  deck-a/deck-b fixtures: must complete ≥ 1 episode within 60 s, the
  episode must have a non-null `terminal.winner`, total moves must
  be ≤ 300, no `worker.error` events.

### Depends on

- 6-002d (handle-mode IPC) — landed in this branch.
- 6-002c (closure-barrier) — landed.
- Implicitly: REQ-005's `HeuristicPolicy` (long-shipped).

## Acceptance Criteria

- [ ] `TrainConfig` carries `self_play_opponent: str = "self"`; values
      `"self"` and `"heuristic"` are accepted, all others raise
      `ValueError` at config load.
- [ ] `_WorkerArgs` (or equivalent worker boot payload) exposes
      `opponent_policy_factory: Callable[[], Policy] | None`. When
      `None`, every call site behaves bit-identically to today (the
      existing 462/462 unit suite must remain green and the existing
      MCTS integration tests must remain green).
- [ ] When `opponent_policy_factory` is set, `_play_episode` calls
      `network_policy.select_action` only on moves where
      `state.activePlayer == training_side`, and calls
      `opponent_policy.select_action` on every other move.
- [ ] `_PendingSample` (and thus the eventual `TrainingSample` written
      to replay) is emitted only on training-side moves. Heuristic
      moves are still applied to the engine, but produce no learning
      sample.
- [ ] `training_side` alternates per game in deterministic order
      (e.g. even-indexed games → player1, odd-indexed → player2)
      seeded from the worker's RNG so two reruns with the same
      seed pick the same alternation pattern.
- [ ] On a heuristic-teacher episode that terminates with a
      `terminal.winner`, the emitted training samples carry the
      correct sign of the terminal reward from the training side's
      perspective (+1 if training side won, -1 if lost, 0 if step-cap).
- [ ] Short integration run completes at least one heuristic-teacher
      episode end-to-end in under 60 s with zero worker errors and
      total moves ≤ 300.

## Verification

```bash
cd python && uv run pytest \
  tests/unit/infrastructure/training/test_play_episode_opponent.py \
  -q --no-cov
```

Expected: all new unit tests pass; the default-mode case (no factory)
asserts byte-identical sample stream vs. a baseline.

```bash
cd python && uv run pytest tests/unit -q --no-cov
```

Expected: ≥ 462 passed (no regressions in existing unit suite).

```bash
cd python && uv run pytest \
  tests/integration/infrastructure/training/test_heuristic_teacher_smoke.py \
  -m "" --no-cov -q
```

Expected: 1/1 passed; episode terminal.winner is non-null; moves ≤ 300.

```bash
cd python && uv run lint-imports
```

Expected: 2/2 contracts kept.

## Notes

(Empty. Filled by REVIEW agent on failure.)
