# ADR 011: Continuous interleaved loop — orchestration concretes

**Status**: Accepted
**Date**: 2026-05-08
**Deciders**: Guilherme (asynchronous; will sign off on read), AI pair-programming partner

## Context

ADR-004 committed to a continuous interleaved self-play + training loop. It named the *what* (workers always producing, trainer always consuming, eval-gated promotion via symlink rename) but deferred the *how*: replay-buffer mechanism, worker count default, eval cadence, symlink path strategy, shutdown protocol. 6-006 cannot start without those choices nailed down because the integration test `test_continuous_loop.py` and the 6-007 1-hour soak both depend on knowing the cadence, the directory layout, and the shutdown contract.

This ADR pins down those concretes so 6-006 implementation can proceed mechanically and 6-007 has well-defined success criteria.

## Decision

### 1. Process model: multiprocessing with `spawn`, fixed-size worker pool

- One trainer process (the foreground `helperbot train` invocation).
- N worker processes spawned via `multiprocessing.get_context("spawn")`.
- Default `N = max(1, os.cpu_count() // 2 - 1)` — leave one CPU for the trainer + the OS.
- `N` is overridable via YAML (`workers.count`) and CLI (`--workers <n>`).
- Each worker owns its own `HeadlessEngineAdapter` (its own node bridge subprocess). No shared engine across workers.

### 2. Network distribution: symlink + atomic rename inside the run directory

- Per-run layout (relative to `runs/<run-id>/`):
  ```
  runs/<run-id>/
    checkpoints/
      <run-id>-step-<n>.pt   # written by trainer at every promotion
      ...
    current_network/         # symlink → checkpoints/<run-id>-step-<n>.pt
    metrics.jsonl
    summary.json             # written at finalize
    git-commit
    seed
    config.json
  ```
- Trainer writes `runs/<run-id>/checkpoints/<run-id>-step-<n>.pt` (fully written), then atomically `os.rename(temp_symlink, current_network)` so workers always see a complete file.
- Workers `os.readlink("runs/<run-id>/current_network")` at the **start of each game**, never mid-game. If the symlink target hasn't changed, no reload — they keep the network they have.
- The first `current_network` is written by the trainer before any worker starts (initial random weights or warm-start checkpoint).

### 3. Replay buffer: `multiprocessing.Queue` of `EpisodeStep` batches + bounded in-memory buffer on the trainer

- Workers push completed episodes onto a shared `Queue` as `tuple[EpisodeStep, ...]` (one tuple per episode, not per step, to keep the queue rate manageable).
- Trainer maintains a bounded `collections.deque` (capacity from `replay.capacity`, default 50_000 steps) and drains the queue between training steps.
- Sampling: trainer picks a random subset of `batch_size` steps from the deque each train step.
- No on-disk replay buffer in v1. ADR-012 (when written) would revisit if memory pressure becomes an issue.
- Backpressure: when the queue is "full" (default 1024 episodes ≈ ~hundreds of MB worst case), workers `Queue.put` blocks — natural backpressure that prevents the trainer from falling behind.

### 4. Eval cadence and promotion

- Trainer evals every `eval.interval_steps` training steps (default 500). 6-005's `_run_eval_gate` is the unit; the loop calls it inside the train loop.
- Eval opponent: the *currently published* network (via the symlink) — i.e. self-comparison after some training. Promotion threshold and games are per 6-005's `eval_threshold` / `eval_games` / `eval_min_games`.
- On promotion: trainer writes the new checkpoint into `checkpoints/<run-id>-step-<n>.pt`, atomically renames the symlink, emits `eval.report` with `promoted=true`, and a separate `network.promoted` MetricEvent on a new channel.
- On non-promotion: the new checkpoint is still saved (so we have a history) but the symlink is *not* updated.
- The very first promotion is gated only on `wins_a >= eval_min_games / 2` (relaxed initial bar, since self-comparison against random-init has no true "previous best" semantics). Subsequent promotions use the full `eval_threshold`. Captured in 6-006 task spec.

### 5. Shutdown protocol

- `helperbot train` installs a SIGINT handler (also catches SIGTERM).
- On signal: trainer sets `shutdown_event.set()` (a `multiprocessing.Event`). Workers check `shutdown_event.is_set()` between games (not mid-game) and exit cleanly.
- Trainer waits up to `shutdown_timeout` seconds (default 30) for workers to finish their current game. Workers that don't exit are terminated via `process.terminate()`, then `process.join(5)`, then `process.kill()` as last resort.
- Trainer drains the queue one final time, runs a final eval+promotion gate, persists the final checkpoint, writes `summary.json`, and exits 0.
- Second SIGINT during shutdown skips the drain and goes straight to terminate.

### 6. Run-id and directory ownership

- The trainer creates `runs/<run-id>/` at startup. `run-id` is generated as `YYYYMMDDTHHMMSSZ-<8-hex>` (existing `_generate_run_id`).
- The CLI may pass `--run-id` to override; if the directory already exists, the trainer refuses to start unless `--resume` is also passed (deferred — not in 6-006 scope).
- Workers receive `run-id` via the spawn arguments and write nothing to the run directory; they only read `current_network` and emit metrics back through the queue.

### 7. Metrics: who emits what

- `worker.episode_completed` — emitted by **trainer** after dequeuing an episode (not by workers directly), so all metrics serialization stays in one process.
- `trainer.step` — trainer.
- `eval.report` — trainer (per 6-005).
- `network.promoted` — trainer; fields `{from_step, to_step, win_rate, games}`.
- Workers send a tagged tuple `("episode", episode_steps, winner_side, game_id)` on the queue; the trainer translates that into the `worker.episode_completed` MetricEvent.

## Rationale

- **`spawn` over `fork`** because PyTorch + CUDA are not fork-safe, and the node bridge subprocess management is cleaner with a fresh interpreter.
- **Symlink-and-rename** is the canonical Linux atomic-publish pattern and survives crash-during-write (the workers either see the old target or the new one, never a partial file).
- **`multiprocessing.Queue` over a shared-memory ring** because correctness > performance for the v1 loop; the queue's pickling overhead at episode granularity is small (one episode per minute or so per worker on the current bridge throughput).
- **Eval interval of 500 steps** is a starting point chosen to match KataGo/Lc0 conventions adjusted for our smaller model + smaller batch size; tunable per run.
- **Worker count `N = cpu/2 - 1`** is conservative — bridge subprocesses are I/O-bound but the JS runtime itself can saturate a core. This leaves headroom for the trainer + GPU + OS.

## Consequences

### Positive

- The directory layout is standard and human-inspectable: `current_network` always points at the active checkpoint; the full history is in `checkpoints/`.
- Shutdown is bounded and explicit; no orphan workers.
- 6-007 (1-hour soak) has clear success criteria: ≥ 1 promotion event, no crashes, summary.json written.

### Negative

- Per-worker bridge subprocess means `N` workers = `N` extra `node` processes. On RTX 3050 + 8-core CPU that's 3 workers + 3 bridge subprocesses + 1 trainer + 1 GPU process — fits in ~6 GB RAM but tight. Mitigation: the per-worker process recycle threshold from `HeadlessEngineAdapter` already caps subprocess memory growth.
- `spawn` start method means worker startup pays the full Python import cost (~1-2 s). At 1-2 s startup × 1 game per 30 s, this is a < 7% overhead, acceptable.
- The replay buffer in memory caps total run length: at 50_000 steps capacity, a ~2-hour run will fully turn over the buffer twice. Acceptable for v1; revisit if 6-007 shows training divergence from rapid turnover.

### Neutral

- The `worker_count` config is exposed but defaults to `cpu/2 - 1`, which means a 4-core machine gets 1 worker (effectively single-process). On the user's RTX 3050 box (8 cores), default = 3 workers — the design target.

## Alternatives Considered

| Alternative | Pros | Cons | Why Rejected |
|---|---|---|---|
| Threading instead of multiprocessing | Simpler shutdown; no pickling | GIL contention on numpy/torch encoding; PyTorch CUDA + node-subprocess not fork-safe but ok with threads — but ADR-004 already committed to multiprocess | ADR-004 binding; revisit only if multiprocess proves materially worse |
| Async/await (asyncio) trainer with ProcessPoolExecutor workers | Fits the I/O-bound bridge well | Mixing asyncio + torch.optim is awkward; tests harder to write | Conventional thread+queue is simpler and well-tested |
| Disk-backed replay buffer (memory-mapped JSONL) | Survives crashes; unbounded size | Adds I/O latency to every train step; encoding overhead | In-memory deque is sufficient at v1 scale; revisit in a 6-006c follow-up if needed |
| Run trainer + workers under one process via threads | Simplest ops | GIL kills throughput; CUDA context contention | Phase 6 needs real parallelism for 6-007 to be meaningful |
| Trainer pulls episodes via filesystem (workers write JSONL files) | Crash-resilient; debuggable | Filesystem becomes the bottleneck at scale; harder to bound buffer | Queue is the right abstraction for the v1 loop |

## Implementation

- `python/src/helperbot/infrastructure/training/_network_distribution.py` — pure file-ops helper:
  - `publish_network(run_dir, step, state_dict) -> Path` writes the checkpoint and atomically updates `current_network`.
  - `read_current_network_path(run_dir) -> Path | None` resolves the symlink target, returning None if it doesn't exist.
  - Tests cover: write+read round-trip, atomic rename does not leave a half-state visible, missing symlink returns None.
- `python/src/helperbot/infrastructure/training/_worker.py` — module with the worker entry point used by `multiprocessing`. Reads `current_network` at game start, plays one self-play game with `MctsPolicy`, pushes the resulting `tuple[EpisodeStep, ...]` onto the queue.
- `python/src/helperbot/application/usecases/train_policy.py` — `execute()` is restructured: spawn workers, drain queue + train in interleaved loop, run eval+promotion every `config.eval_interval_steps`, handle SIGINT.
- `python/tests/integration/infrastructure/test_continuous_loop.py` — slow integration test that runs a tiny continuous loop (2 workers, 30-second wall-time cap, stub engine that produces deterministic episodes) and asserts the queue drained, ≥ 1 train step ran, no orphan workers after shutdown.

## Success Metrics

- 6-007 completes a 1-hour run without crash.
- ≥ 1 `network.promoted` event in the 1-hour run.
- Trainer steps/sec measured during steady state ≥ 5 (sanity floor; will be higher with 3 workers).
- Worker bridge subprocess RSS does not grow more than 50% over the run.

## Amendment 2026-05-08 — queue carries encoded samples, not raw `EpisodeStep`

§3 originally said "Workers push completed episodes onto a shared Queue as `tuple[EpisodeStep, ...]`". While implementing the worker entry point (6-006b), it became clear that `EpisodeStep` alone is **not sufficient** for the trainer to encode samples for `_train_one_step`:

- `EpisodeStep.state` carries the engine view but NOT the per-step `legal_actions` sequence.
- `_train_one_step` requires `action_features = net.encode_actions(legal_actions)` for cross-entropy across actions.
- Reconstructing `legal_actions` after the game closes would require replaying the engine — defeats the purpose of in-process encoding.
- `EpisodeStep.mcts_visits` is keyed by `_action_key(wire)` strings (canonical order), but the ordering of `legal_actions` at decision time is what the trainer's index-based loss needs. The two are reconcilable but not at zero cost.

**Amended decision:** workers push **encoded `TrainingSample` tuples** on the queue, not raw `EpisodeStep`. The encoding (zone_indices, scalars, action_features, chosen_action_index, mcts_visits) happens **inside the worker process** while `legal_actions` is still in scope. The trainer dequeues pre-encoded samples directly into its replay deque. Concretely:

- Worker still produces `EpisodeStep` for the persisted replay (debugging / 6-007 audit / `replay_cmd` consumers).
- Worker ALSO produces a parallel `tuple[TrainingSample, ...]` keyed on the same step indices.
- Both go onto the queue together, e.g. as `WorkerProductionRecord(steps, samples, winner_side, n_steps)`.
- Trainer pulls samples directly into its `deque[TrainingSample]`. The `EpisodeStep` tuple is consumed by the metrics emitter (for `worker.episode_completed`) and optionally written to a per-run replay JSONL.

Implementation impact:
- 6-006b's `WorkerEpisode` shape is missing the encoded-samples field; it must be extended in 6-006c (or as an addendum 6-006b' patch).
- `_TrainingSample` (currently private in `train_policy.py`) needs to be promoted to a public type so workers can import it. Suggest renaming to `TrainingSample` and exporting from `helperbot.application.usecases.train_policy`.
- The cost of encoding moves from "trainer thread does 1× per train step" to "worker process does 1× per move" — a **net win** because workers are CPU-idle during MCTS evaluation periods anyway.

Replay buffer in §3 stays in-memory (deque of `TrainingSample`); this amendment only changes what flows onto the queue.

## Review Date

Revisit if (a) the 6-007 1-hour run reveals memory pressure or queue-saturation issues, (b) we move to multi-machine training, (c) the disk-backed replay buffer becomes necessary for crash resilience.

## Related Decisions

- ADR-002 (PyTorch boundary) — workers and trainer both import torch; this is within the named training-loop exception.
- ADR-004 (continuous interleaved) — this ADR is the implementation of that decision.
- ADR-005 (pure terminal reward) — workers compute reward from episode terminal; no shaping introduced.
- ADR-009 (search-time game model) — workers use the perfect-info self-play `MctsPolicy` per ADR-009; play-time variant is 6-009.
- ADR-010 (search-state snapshot strategy) — workers' MCTS uses Path A (action-replay) per the 6-000 decision.
