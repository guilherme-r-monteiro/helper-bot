---
updated: 2026-05-10T23:30:00Z
mode: BUILD
phase: 6
---

## Current State

**Mode:** BUILD
**Active task:** none — 6-002d (IPC throughput) + 6-010 (heuristic-teacher
training mode) both shipped and in review. ADR-013 records the
methodology pivot.
**Tasks in review:** 6-009b, 6-009c, 6-006b, 6-002c, 6-002d, 6-010;
6-006 (older, unchanged)
**Phase:** 6 of 11 — MCTS + AlphaZero
**PRD status:** Approved (REQ-021 added 2026-05-06)
**Architecture status:** Approved (ADR-010 + ADR-013)
**Branch tip:** `feat/phase-6-search-time-game-model` at `708d17f`
(6-002d shipped); uncommitted: ADR-013, 6-010 task,
`_worker.py` / `train_policy.py` / `train_cmd.py` / 1h-stability config
changes for heuristic-teacher mode, + 2 new test files.

## Resume Here

Commit the 6-010 work, push to `gpu-host`, and re-run the 1-hour
6-007 soak with the new `self_play_opponent: heuristic` config. With
the heuristic terminating games naturally in ~200 moves (vs the 5000
step-cap of pure random self-play), the 100-episode bar becomes
reachable.

```bash
cd .
git add docs/decisions/013-heuristic-teacher-warm-start.md \
        docs/decisions/index.md \
        docs/tasks/review/6-010-heuristic-teacher-training-mode.md \
        docs/status.md \
        python/configs/train.alphazero.1h-stability.yaml \
        python/src/helperbot/application/usecases/train_policy.py \
        python/src/helperbot/infrastructure/cli/train_cmd.py \
        python/src/helperbot/infrastructure/training/_worker.py \
        python/tests/integration/infrastructure/test_worker.py \
        python/tests/unit/infrastructure/training/test_play_episode_opponent.py
# Then: git commit, push gpu-host, ssh gpu-host 'bash /tmp/run-6-007.sh'
```

The prior soak's `/tmp/6-007-train.log` will be overwritten by the
launcher (it uses `exec >/tmp/6-007-train.log 2>&1`); no manual cleanup
needed. The acceptance bars are unchanged: ≥ 100
`worker.episode_completed`, ≥ 1 `network.promoted`, zero `worker.error`.

## What's Left for Phase 6

- **6-006b** ✅ Periodic checkpoint + resume — shipped (in review).
- **6-002c** ✅ closure-barrier — shipped (in review).
- **6-002d** ✅ blob-IPC throughput — 3× IPC speedup, gpu-host
  verified (refs flowing, no errors); in review.
- **6-010** ✅ heuristic-teacher training mode — shipped (in review).
  ADR-013 records the methodology pivot. Default unchanged
  (`self_play_opponent: self`); 1h-stability config opts in to
  `self_play_opponent: heuristic`.
- **6-007** 1-hour stability training run on gpu-host (REQ-014).
  Re-runnable now with the heuristic-teacher knob.
- **6-008** CHECKPOINT-alphazero-stable — verifies the 6-007 run
  cleared bars.
- **6-009** ↳ split into:
  - **6-009a** ✅ determinization sampler.
  - **6-009b** ✅ blob determinization scrubber (in review).
  - **6-009c** ✅ PlayTimeMctsPolicy + non-cheating audit (in review).
  - **6-009d** 50-game strength test on gpu-host.

## Last Session Summary

**What was done (2026-05-10 22:00 → 23:30 UTC):**

- Launched and monitored 6-007 1-hour soak on gpu-host after
  6-002d landed. Soak proved the IPC fix works (snap-counter rose
  steadily to 45 k across 38 min, zero `worker.error`, no
  stream-desync) but emitted **zero episodes** in 38 minutes. Root
  cause was *not* throughput — it was the *training methodology*:
  random-init net produces near-infinite stalemates that hit
  `max_steps=5000`, and one episode takes 80+ min wall-clock at the
  observed move rate. 100-episode bar is structurally unattainable
  with random self-play at any IPC speed.
- Wrote **ADR-013** (`docs/decisions/013-heuristic-teacher-warm-start.md`):
  documents the decision to add a `self_play_opponent: self | heuristic`
  config knob so episodes can be played as network-vs-heuristic during
  cold-start. Heuristic already wins 200/200 vs random with avg game
  length 193.7 moves (see `req-005-heuristic-vs-random` report), so
  mixed-mode episodes terminate naturally in minutes rather than
  capping at 5000 steps. Faithful to REQ-004's intent because the
  trained policy still uses MCTS lookahead and the acceptance bar
  is on the trained checkpoint's behaviour, not on the training
  schedule. ADR also lists the alternatives considered (lowering
  `max_steps`, multi-day soak, smaller net) and why each was rejected.
- Filed and shipped **6-010** (`docs/tasks/review/6-010-heuristic-teacher-training-mode.md`):
  - `TrainConfig.self_play_opponent: str = "self"` (validates against
    `{"self", "heuristic"}`).
  - `TrainPolicy.opponent_policy_factory: Callable[[], Policy] | None`
    field; validated against `self_play_opponent='heuristic'`
    requirement at `_execute_continuous` startup.
  - `WorkerLaunchArgs.opponent_policy_factory` field; threaded
    through worker spawn.
  - `worker_main` alternates `training_side` between `player1`/`player2`
    per game (even/odd `games_played`) when opponent factory is set.
  - `run_one_episode(..., opponent_policy_factory, training_side)`
    instantiates the opponent alongside `MctsPolicy`.
  - `_play_episode` dispatches `select_action` by `active_player` and
    emits `_PendingSample` **only** for training-side moves; non-training
    moves still apply to the engine but produce no learning sample.
  - `_resolve_self_play_opponent_factory` in `train_cmd.py` builds a
    `HeuristicPolicy` factory when config requests it.
  - `train.alphazero.1h-stability.yaml` flipped to
    `self_play_opponent: heuristic`.
- Tests added:
  - `python/tests/unit/infrastructure/training/test_play_episode_opponent.py`
    (3 tests): self-play mode unchanged; heuristic mode emits samples
    only for training-side moves; training-side alternation works for
    both `player1` and `player2`.
  - `python/tests/integration/infrastructure/test_worker.py` (+2):
    `run_one_episode(..., opponent_policy_factory=HeuristicPolicy,
    training_side=_PLAYER1)` emits exactly half the samples (P1 only)
    with all rewards = +1.0 (P1 wins the stub game). Pairing validation:
    setting only one of `opponent_policy_factory` / `training_side`
    raises `ValueError`.

**Test counts at session close:**
- Python unit: 465/465 (was 462; +3 in test_play_episode_opponent.py).
- Python integration test_worker: 6/6 (was 4; +2).
- Python integration MCTS + PlayTime: 9/9 (regression check).
- Import-linter: 2/2 contracts kept.

**Why it stopped here:** Implementation complete locally; the only
remaining acceptance bar is the gpu-host soak. The prior soak is
still alive on gpu-host (the auto-mode classifier blocked the
unilateral kill); it self-terminates at the wall-time cap (~23:53 UTC).
Stopping for the user to commit + push + re-launch.

## Blockers

- **6-007 gpu-host soak verification pending.** Branch needs
  `708d17f + 6-010 commit` pushed. Old soak is alive on gpu-host
  and will self-terminate at its `max_wall_time_seconds: 3600` cap.
- **PlayTimeMctsPolicy still requires the full blob in Python.** Not
  gating for 6-007. Filed as follow-up in 6-002d notes for 6-009d's
  50-game strength test.
- **Bridge snapshot cache growth observed** during the 6-007 soak: each
  worker bridge held ~840 MB RSS at 38 min. Releases appeared to fire
  (strace showed `release_snapshot` cmds + `snapshot_released` events)
  but VmRSS kept climbing. Likely V8 not returning memory to the OS,
  but could be a real retention bug. Not gating but worth a smaller
  repro before a multi-day run.

## Recent Decisions

| Decision | Rationale | Date |
|---|---|---|
| ADR-013: heuristic-teacher warm-start (alongside pure self-play) | Random self-play produces 5000-step stalemate episodes; heuristic-vs-net terminates in ~200 moves and gives the network a real learning signal from move 1. Faithful to REQ-004 (the trained policy still uses MCTS); opt-in via config knob. | 2026-05-10 |
| 6-002d: opaque server-side snapshot handle (not msgpack, not delta) | Cheapest lever that eliminates the 1 MB JSON serialize/parse on both sides without touching the wire format or the blob schema. 3× speedup measured locally; verified on gpu-host. | 2026-05-10 |
| `MctsPolicy._release_tree_snapshots` runs in finally; duck-types on `engine.release_snapshot` | Keeps blob-mode adapters working unchanged; handle-mode prevents unbounded bridge-side cache growth during search. | 2026-05-10 |
| `build_headless_engine_factory` defaults to `snapshot_mode='handle'` | 6-007 self-play workers are the hot path; flipping the default makes the speedup automatic and the orchestrator-side `engine` (used only for eval setup) still gets the safer blob default. | 2026-05-10 |
| PlayTimeMctsPolicy stays on blob mode for now | It parses the snapshot blob in Python to derive determinization constraints; handle mode's small ref envelope does not carry that data. Filed an `extract_constraints` follow-up rather than blocking 6-007 on it. | 2026-05-10 |
