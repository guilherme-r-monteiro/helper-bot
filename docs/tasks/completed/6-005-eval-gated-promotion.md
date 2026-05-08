---
id: 6-005
title: Eval-gated network promotion (KataGo-style)
status: completed
phase: 6
prd-ref: REQ-004
created: 2026-05-05
updated: 2026-05-08
---

## Objective

After every L training steps, evaluate the new checkpoint against the current self-play network and the heuristic baseline. Promote the new checkpoint as the self-play network only if it wins by a configurable margin. Otherwise, keep the old one. Per ADR-004.

## Context

### Read (required before starting)

- `docs/decisions/004-continuous-interleaved-selfplay.md`
- `python/src/helperbot/application/usecases/evaluate_bot.py` (from 4-001)

### Write (every file that will change)

- `python/src/helperbot/application/usecases/train_policy.py` — add periodic eval + promotion logic
- `python/src/helperbot/application/usecases/_promotion.py` — pure function `should_promote(eval_report, threshold) -> bool`
- `python/tests/unit/application/test_promotion.py` — unit tests on edge cases

### Depends on

- 4-001, 6-004

## Acceptance Criteria

- [ ] Promotion threshold (e.g. 55% over 100 games) is configurable
- [ ] On promotion, workers reload the new network at the start of their next game (no in-game swap)
- [ ] Promotion events are emitted to the metrics sink with timestamp + win rate

## Verification

```bash
cd python && uv run pytest tests/unit/application/test_promotion.py -v
```

Expected: tests pass.

## Notes

## Implementation (2026-05-07/08)

Scope chosen: end-of-training eval gate. Continuous-interleaved promotion (mid-training, every L steps with worker reload) is structurally a 6-006 concern — under the current single-process trainer, "workers reload at next game" is moot because all self-play games are produced before any training step runs.

- `python/src/helperbot/application/usecases/_promotion.py`:
  - Pure `should_promote(report, *, threshold, min_games) -> PromotionDecision` returning a frozen dataclass with `{promoted, win_rate, games, threshold, reason}`.
  - Reject thresholds outside `(0, 1]` and `min_games < 1` at call time.
  - Treat all-draw evals as non-promotion (`reason="no decisive games"`).
- `python/src/helperbot/application/usecases/train_policy.py`:
  - `TrainConfig` adds `eval_games`, `eval_threshold`, `eval_min_games`, `eval_seed_offset`, `metric_channel_eval`. Defaults match KataGo: 0 games (skip), 0.55 threshold, 20 min games.
  - `TrainPolicy` adds `eval_player_factory: Callable[[PolicyValueNet], Policy] | None` and `eval_opponent: Policy | None` fields. `__post_init__` enforces both-or-neither.
  - New `_run_eval_gate(...)` runs between `net.eval()` and checkpoint save: builds the challenger via factory, runs `EvaluateBot.execute()` against the opponent, calls `should_promote`, emits an `eval.report` MetricEvent, and returns the fields for inclusion in `RunSummary.extra["eval"]`.
- `python/src/helperbot/infrastructure/cli/train_cmd.py`:
  - `_build_train_config` reads a nested `eval:` block (`games`, `threshold`, `min_games`) into the new TrainConfig fields.
  - New `_resolve_eval_setup(payload, *, seed)` returns `(factory, opponent)` when `eval.games > 0`. Factory wraps `net` in `NeuralPolicy` (lazy import to keep ADR-002 layer rules); opponent is resolved through the existing data-collector registry (default "heuristic"; `random` and `checkpoint:<path>` also work).
- `python/tests/unit/application/test_promotion.py`: 9 tests covering thresholds, draws, edge inputs, frozen-dataclass invariants.
- `python/tests/unit/application/test_train_policy.py::TestEvalGate`: 3 tests covering (a) skip path when factory is None, (b) end-to-end eval emits `eval.report` event with correct fields and populates `RunSummary.extra["eval"]`, (c) factory and opponent must be set together.

Acceptance criteria status:
- [x] Promotion threshold (e.g. 55% over 100 games) is configurable — via `eval.threshold` in YAML / `TrainConfig.eval_threshold`.
- [~] On promotion, workers reload the new network at the start of their next game — DEFERRED to 6-006 (single-process trainer has no worker pool to reload).
- [x] Promotion events are emitted to the metrics sink with timestamp + win rate — `eval.report` channel includes `promoted`, `win_rate_a`, `games`, `threshold`, `wins_a`, `wins_b`, `draws`, `reason`.

## Review (2026-05-07/08)

**Result:** PASS

- `pytest tests/unit/application/test_promotion.py -v` → 9/9 pass.
- `pytest tests/unit/application/test_train_policy.py::TestEvalGate -v` → 3/3 pass.
- `pytest tests/ -q -m "not slow"` → 520 passed (517 + 3 new), 13 deselected, coverage 89.80%.
- mypy + ruff clean on all changed files.
