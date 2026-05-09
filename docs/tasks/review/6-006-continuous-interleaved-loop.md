---
id: 6-006
title: Continuous interleaved self-play + training loop (multiprocess orchestration)
status: backlog
phase: 6
prd-ref: REQ-004
created: 2026-05-05
updated: 2026-05-08
---

## Objective

Restructure `TrainPolicy.execute()` from sequential (all self-play, then all training, then optional eval) into the continuous-interleaved loop pinned by ADR-004. Spawn N workers that produce episodes via MCTS self-play; the trainer drains the queue and steps continuously, evaluating + promoting every L training steps. Survives SIGINT cleanly. ADR-011 (2026-05-08) pins the orchestration concretes; this task is the implementation of that ADR.

## Context

### Read (required before starting)

- `docs/decisions/004-continuous-interleaved-selfplay.md` — original direction
- `docs/decisions/011-continuous-loop-orchestration.md` — concretes (process model, replay buffer, eval cadence, shutdown). Implementation must match this verbatim unless ADR-011 is amended first.
- `docs/decisions/006-node-subprocess-lifecycle.md` — per-worker bridge subprocess lifecycle
- `python/src/helperbot/application/usecases/train_policy.py` — current sequential `execute()` to be restructured
- `python/src/helperbot/infrastructure/training/_network_distribution.py` (from 6-006a) — `publish_network` + `read_current_network_path`
- `python/src/helperbot/infrastructure/training/replay_buffer.py` — existing `ReplayBuffer` (in-memory deque), used by the trainer
- `python/src/helperbot/application/usecases/_promotion.py` (from 6-005) — `should_promote`
- `python/src/helperbot/infrastructure/cli/train_cmd.py` — CLI shape, `_resolve_eval_setup`, `_resolve_data_collector_factory`

### Write (every file that will change)

- `python/src/helperbot/infrastructure/training/_worker.py` — worker entry point. Reads `current_network`, builds `MctsPolicy`, plays one self-play game per call, pushes `(EpisodeStep, ...)` onto the shared `multiprocessing.Queue`. Loops until `shutdown_event.is_set()` or `max_games` reached.
- `python/src/helperbot/application/usecases/train_policy.py` — final shape:
  - `execute()` becomes the orchestrator: spawns workers via `multiprocessing.get_context("spawn")`, runs the train loop concurrently with worker production, drains the queue, evaluates every `eval.interval_steps`, promotes via `publish_network`, handles SIGINT.
  - New `TrainConfig.eval_interval_steps: int = 500`, `TrainConfig.workers: int = 0` (0 = ADR-011 default = `max(1, cpu//2 - 1)`).
  - The existing 6-005 `_run_eval_gate` is the unit called every `eval_interval_steps`; it is re-used, not replaced.
- `python/src/helperbot/infrastructure/cli/train_cmd.py` — pass through `--workers` flag and `workers:` YAML key. Surface `eval.interval_steps` in the `eval:` block.
- `python/configs/train.alphazero.yaml` — add `eval: { interval_steps: 500, games: 50, threshold: 0.55 }` and `workers: 0` (= default-by-CPU).
- `python/tests/integration/infrastructure/test_continuous_loop.py` — fast (NOT slow) integration test using a stub engine satisfying `IGameEngine` + `IExpandEngine`. Uses 2 workers, 30-second wall-time cap, deterministic stub. Asserts: queue drained ≥ N episodes, ≥ 1 train step ran, ≥ 1 `eval.report` event, no orphan workers after shutdown (verified via `multiprocessing.active_children()`). The 5-minute real-bridge soak is 6-007's job, NOT this task's.

### Depends on

- 6-005 (eval gate hook)
- 6-006a (network distribution helper) [completed 2026-05-08]
- ADR-011

## Acceptance Criteria

- [ ] Workers and trainer run in parallel processes within one CLI invocation (verified via `multiprocessing.active_children()` in the integration test)
- [ ] Network reload is atomic (symlink rename via `_network_distribution.publish_network`) — workers never see a partial file (verified by 6-006a tests + integration test loads a known-good network at game start)
- [ ] Graceful shutdown: SIGINT to trainer cleanly stops all workers within `shutdown_timeout` seconds (default 30), persists final checkpoint, writes summary (test simulates SIGINT via `os.kill(os.getpid(), signal.SIGINT)` from a timer thread)
- [ ] At least one promotion event emitted in the integration test's short run (relaxed first-promotion bar per ADR-011 §4)
- [ ] `pytest tests/ -q -m "not slow"` stays green; coverage ≥ 89%
- [ ] Layer-rules contract: any new modules importing torch are in the ADR-002 ignore list

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure/test_continuous_loop.py -v
```

Expected: passes within ~60 seconds (uses stub engine, NOT the node bridge).

```bash
cd python && uv run pytest tests/ -q -m "not slow"
```

Expected: full non-slow suite green; coverage ≥ 89%.

## Notes

The integration test uses a stub engine — NOT the node bridge — so it can run in CI and finish in seconds. The 5-minute (or 1-hour) real-bridge soak lives in 6-007.

ADR-011 is the source of truth for the design; if implementation reveals a constraint that argues for a different choice, AMEND ADR-011 BEFORE deviating in code. Examples of legitimate amendments: bridge subprocess startup cost dominates worker overhead and forces a higher `max_games` per worker; queue pickling overhead at episode granularity becomes the bottleneck and forces step-granularity; SIGINT propagation through `multiprocessing.spawn` requires a different shutdown protocol on this Python version.
