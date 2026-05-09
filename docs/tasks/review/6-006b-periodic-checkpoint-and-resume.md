---
id: 6-006b
title: Periodic checkpoint + resume — make multi-day training interruptible
status: backlog
phase: 6
prd-ref: REQ-009, REQ-008
created: 2026-05-09
updated: 2026-05-09
---

## Objective

Make the continuous interleaved training loop interruptible across sessions: write a full
checkpoint (model weights + optimizer state + replay buffer + training scalar counters)
every N train steps, and add a `--resume-from` CLI flag that picks up exactly where the
prior session stopped. Today the loop only persists a final checkpoint on graceful
shutdown, which means an interrupted multi-hour run loses the replay-buffer warmup, the
optimizer momentum, and the train-step counter — making it impractical to free the
workstation periodically. This task is a prerequisite for any training run longer than
the 6-007 1-hour soak.

## Context

### Read (required before starting)

- `docs/prd/full-prd.md#REQ-009` — versioned training pipeline (checkpoints are the
  central artifact)
- `docs/prd/full-prd.md#REQ-008` — reproducibility tolerance band (resume must produce
  results within the same documented band as a continuous run)
- `docs/decisions/011-continuous-loop-orchestration.md` — orchestration concretes that
  checkpoint cadence must respect (worker shutdown, eval gate, network publication)
- `python/src/helperbot/application/usecases/train_policy.py` — current `execute()`
  loop; final-checkpoint write at lines 546–557; the train_step_count / replay /
  optimizer state that must be persisted
- `python/src/helperbot/application/ports/checkpoint_store.py` — `Checkpoint` dataclass
  + `ICheckpointStore` Protocol (already has save/load/list)
- `python/src/helperbot/infrastructure/adapters/disk_checkpoint_store.py` — concrete
  store; already has `load_into(checkpoint, model=..., optimizer=...)`
- `python/src/helperbot/infrastructure/training/replay_buffer.py` — `ReplayBuffer`
  shape; the in-memory `deque[TrainingSample]` instance built inside `execute()` at
  line 419
- `python/src/helperbot/infrastructure/cli/train_cmd.py` — argparse surface; existing
  `--checkpoint-dir`, `--max-wall-time-seconds`, `--max-total-train-steps`

### Write (every file that will change)

- `python/src/helperbot/application/ports/checkpoint_store.py` — extend `Checkpoint`
  with two new optional fields: `train_step_count: int` (so resumed loops continue the
  step counter without restart) and `replay_buffer_path: str | None` (sibling artifact
  pointer; `None` for legacy/test checkpoints). Treat the dataclass change as
  backwards-compatible: deserializers that find missing keys default `train_step_count`
  to the existing `step` field and `replay_buffer_path` to `None`.
- `python/src/helperbot/infrastructure/training/_replay_persistence.py` — new module:
  `dump_replay(buffer, path)` and `load_replay(path) -> deque[TrainingSample]`.
  Pickle-based; atomic via temp-file + rename (mirror `disk_checkpoint_store.save`).
  Records the `replay_capacity` so a resume into a different-capacity config raises a
  clear error rather than silently truncating.
- `python/src/helperbot/infrastructure/adapters/disk_checkpoint_store.py` — read/write
  the two new `Checkpoint` fields; on save, `replay_buffer_path` is recorded as a path
  *relative* to the checkpoint store root so the bundle can be moved between hosts.
- `python/src/helperbot/application/usecases/train_policy.py`:
  - Add `TrainConfig.checkpoint_interval_steps: int = 1000` (0 = disabled, >=1 = save
    every N train steps in addition to the final-on-shutdown save).
  - Add `TrainConfig.resume_from: CheckpointId | None = None`. When set, the loop
    must: load model + optimizer via `load_into`; set `train_step_count` from the
    checkpoint; if `replay_buffer_path` is set and exists, load the replay buffer.
    Resume is not allowed across an incompatible `config_hash` — raise a typed
    `ResumeIncompatibleError` with both hashes in the message.
  - Inside the train loop, at every `checkpoint_interval_steps` boundary, write a
    checkpoint with id `f"{run_id}-step-{train_step_count}"` and a sibling replay
    buffer file. The save must be atomic (existing `os.replace` path) and must not
    block worker production for more than 100 ms p95 on the 50k-capacity buffer.
  - The existing final-on-shutdown save keeps its current id pattern (`{run_id}-final`)
    so downstream consumers (eval CLI, export bundle) keep working unchanged.
- `python/src/helperbot/infrastructure/cli/train_cmd.py`:
  - Add `--resume-from <checkpoint_id>` flag (string; resolved against
    `--checkpoint-dir` or its YAML equivalent). On parse, look up the id via
    `DiskCheckpointStore.list()` and fail fast if missing.
  - Add `--checkpoint-interval-steps <int>` flag mirroring the YAML key.
- `python/configs/train.alphazero.yaml` — add `checkpoint_interval_steps: 1000`. Leave
  `resume_from` unset by default.
- `python/tests/unit/application/usecases/test_train_policy_checkpoint_resume.py` — unit
  test using the existing in-memory engine stubs from
  `tests/integration/infrastructure/test_continuous_loop.py`. Asserts:
  (a) periodic checkpoint files appear at the prescribed step boundaries;
  (b) resume from one of those files reproduces the same `train_step_count` and the
  same model state hash bytes;
  (c) resume across an incompatible `config_hash` raises `ResumeIncompatibleError`.
- `python/tests/unit/infrastructure/training/test_replay_persistence.py` — round-trip
  test for `dump_replay` / `load_replay`: empty buffer, full buffer, capacity-mismatch
  raises.
- `python/tests/integration/infrastructure/test_train_resume.py` — fast (NOT slow)
  integration test that runs the continuous loop with the stub engine for ~5 s,
  triggers a periodic checkpoint, kills the process via SIGINT, and resumes in a new
  process using `--resume-from`. Asserts that the resumed run continues from the
  recorded `train_step_count` and reaches the eval-gate cadence on schedule.

### Depends on

- 6-006: continuous interleaved loop — periodic checkpoints insert into the train loop
  established by 6-006; resume relies on the loop's startup ordering.

## Acceptance Criteria

- [ ] Given `checkpoint_interval_steps: 1000`, a fresh training run writes a checkpoint
      at step 1000, 2000, 3000, ... in the configured `--checkpoint-dir`, each with the
      corresponding `step-NNNN` id and a sibling replay buffer file.
- [ ] Given a checkpoint at step 2000, `train --resume-from <id>` initializes
      `train_step_count = 2000`, loads the model state into the policy network so its
      state-dict bytes hash equals the saved model's, loads the optimizer state, and
      restores the replay buffer to the saved size.
- [ ] Given two runs with the same seed and config — one continuous, one stopped at
      step 2000 and resumed — the final model state-dict bytes hash matches OR
      win-rate against the heuristic baseline differs by ≤ 2 percentage points over 200
      games (the REQ-008 tolerance).
- [ ] Given a `--resume-from` whose stored `config_hash` differs from the current
      config's hash, `execute()` raises `ResumeIncompatibleError` before spawning any
      worker.
- [ ] Periodic-save wall time is < 100 ms p95 measured over 10 saves on a full
      50k-capacity replay buffer (no measurable impact on worker throughput).
- [ ] `pytest tests/ -q -m "not slow"` stays green; coverage ≥ 89%.
- [ ] `lint-imports` reports 2/2 contracts kept; no new module imports torch in the
      application layer.

## Verification

```bash
cd python && uv run pytest tests/unit/application/usecases/test_train_policy_checkpoint_resume.py tests/unit/infrastructure/training/test_replay_persistence.py tests/integration/infrastructure/test_train_resume.py -v
```

Expected: all three test files green within ~30 s.

```bash
cd python && uv run pytest tests/ -q -m "not slow"
```

Expected: full non-slow suite green; coverage ≥ 89%.

```bash
cd python && uv run lint-imports
```

Expected: 2/2 contracts kept.

```bash
cd python && uv run helperbot train --config configs/train.alphazero.continuous-smoke.yaml --seed 0 --max-wall-time-seconds 120 --checkpoint-interval-steps 50 --checkpoint-dir runs/resume-smoke/checkpoints
```

Expected: at least one periodic checkpoint file is written under
`runs/resume-smoke/checkpoints/` with the expected id pattern, plus the final
checkpoint on graceful exit.

```bash
cd python && uv run helperbot train --config configs/train.alphazero.continuous-smoke.yaml --seed 0 --max-wall-time-seconds 60 --checkpoint-interval-steps 50 --resume-from <id-from-prior-step> --checkpoint-dir runs/resume-smoke/checkpoints
```

Expected: stdout shows a "resuming from step <N>" log line; the run continues the step
counter from the resumed checkpoint rather than starting at 0; exits cleanly.

## Notes

The 50k-replay-buffer pickle is roughly 50–500 MB depending on episode size. On the
local NVMe and on gpu-host's storage that's well under the 100 ms budget for
periodic saves; if a future profile shows otherwise, the obvious fallback is to
serialize as numpy `.npz` or to skip every K-th save. Do not optimize prematurely —
the unit test pins p95 < 100 ms on the standard config and that's the gate.

This task does NOT add a `current_network` symlink rewrite to the periodic save path.
The champion network published via `_network_distribution.publish_network` keeps its
existing semantics (only updated on eval-gate promotion). Periodic checkpoints are a
*recovery* artifact; the published champion remains the *deployment* artifact.
