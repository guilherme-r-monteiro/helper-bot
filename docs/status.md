---
updated: 2026-05-08T20:30:00Z
mode: BUILD
phase: 6
---

## Current State

**Mode:** BUILD
**Active task:** 6-006c continuous interleaved loop — implementation **landed** (commits `e486453`, `d2f2573`); workstation eval pending
**Tasks in review:** none (REVIEW agent not yet spawned for 6-006)
**Recently completed (2026-05-08, evening):** 6-006c orchestration (multiprocess spawn, Queue, replay deque, eval+promotion gate, SIGINT shutdown), CLI wiring for continuous-mode YAML/flags, copyreg pickle support for MappingProxyType, torch.multiprocessing sharing strategy = file_system, integration test test_continuous_loop.py
**Phase:** 6 of 11 — MCTS + AlphaZero
**PRD status:** Approved (REQ-021 added 2026-05-06)
**Architecture status:** Approved (Search-Time Game Model section + REQ-021 row added 2026-05-06)
**Branch tip:** `feat/phase-6-search-time-game-model` at `d2f2573`

## Resume Here

1. **Workstation eval is the next concrete action.** gpu-host (`root@<gpu-host-ip>` over vpn0 — RTX 4000 Ada, 32 cores, 62 GB RAM) was bootstrapped this evening with pyenv Python 3.12.7 + nvm Node 22.22.2 + uv 0.11.1, and the helper-bot tree was rsynced to `/root/helper-bot`. `uv sync` (fetches torch) and `npm install` (keyteki bridge) are running in the background as of 20:30 UTC. Once both complete, run the small smoke:
   ```bash
   ssh gpu-host 'cd /root/helper-bot/python && \
     PATH=$HOME/.pyenv/bin:$HOME/.local/bin:$PATH eval "$(pyenv init -)" && \
     PATH="$HOME/.nvm/versions/node/v22.22.2/bin:$PATH" \
     uv run helperbot train \
       --config configs/train.alphazero.continuous-smoke.yaml \
       --seed 11'
   ```
   The config sets workers=2, eval_interval_steps=50, max_wall_time_seconds=1800 (30 min wall cap), replay_capacity=20000. Success bar: ≥1 `network.promoted` in metrics.jsonl, no crashes, `summary.json` written, `current_network` symlink updated post-promotion.

2. **6-006 task file should move backlog → review** once the workstation eval validates the loop; right now it's still in `docs/tasks/backlog/`. The REVIEW agent should run the verification block from the task file.

3. **CLI deviations from 6-006 spec** documented inline in commit `e486453`: `workers=0` retained as legacy sequential mode (rather than ADR-011 auto-default); `workers=-1` selects ADR-011 auto. This was necessary to keep ~30 existing TrainConfig() default-arg tests passing in one PR.

4. **Coverage dropped from 89.5% → 87.76%** because pytest-cov doesn't instrument multiprocessing.spawn children without explicit `--cov-config` setup; the new `_worker.worker_main` is exercised end-to-end by the integration test but doesn't show up in coverage. Acceptable for now; revisit if 6-007 acceptance demands subprocess coverage.

## Last Session

**What was done (2026-05-08 17:00–20:30):**

- ADR-011 walkthrough delivered to user; user approved, asked to "start small and evaluate."
- 6-006c implemented in two commits on `feat/phase-6-search-time-game-model`:
  - `e486453` feat(training): 6-006c continuous interleaved self-play + training loop
  - `d2f2573` feat(cli): wire continuous-mode YAML keys + workers/max-wall-time/max-total-train-steps flags
- 534 non-slow tests passing (+1 new continuous-loop test) at coverage 87.76%.
- gpu-host connection: discovered the vpn0 IP `<gpu-host-ip>` lives in internal-infra docs (15-001-workstation-bringup-real-vendor.md); not in helper-bot or other-project docs. Added `Host gpu-host` to `~/.ssh/config` and saved memory note `gpu-host-wireguard.md`.
- Workstation bootstrap (per-user, no system services touched): apt build-deps for pyenv (libreadline-dev etc), pyenv 3.12.7, nvm + Node 22.22.2, uv 0.11.1. Source rsynced (270 MB).

**Why it stopped here:** Waiting on `uv sync` (large torch download) and `npm install` for keyteki bridge to complete on workstation; both running in background.

## Blockers

- **REQ-003 (live thecrucible.online deployment)** — needs coordination with keyteki maintainers via Discord `#development`. Captured as Phase 9 task `9-001`. Not blocking Phase 6.

## Recent Decisions

| Decision | Rationale | Date |
|---|---|---|
| ADR-011 workers=0 retained as sequential default in TrainConfig (deviation from 6-006 spec) | ~30 existing tests construct TrainConfig() with default args; flipping default to continuous would break them all in one PR. workers=-1 selects ADR-011 auto-default; workers>=1 is explicit. | 2026-05-08 |
| copyreg.pickle global hook for MappingProxyType | MctsVisits/EpisodeStep/GameState/Action all wrap dicts in MappingProxyType for immutability; spawn-mode multiprocessing pickle can't handle the wrapped type by default. One global hook is simpler than per-class __reduce__. | 2026-05-08 |
| torch.multiprocessing sharing_strategy = file_system | Default file_descriptor strategy uses unix sockets that die when the worker exits; file_system uses tempfile-backed shared memory that survives worker death so the trainer can still drain in-flight tensors. | 2026-05-08 |
| ADR-010: search-state snapshot strategy revisited — true blob snapshot + batched MCTS | Action-replay restore + GPU-idle MCTS makes per-game wall time 20-30 min on RTX 3050; bulk self-play (6-006/6-007) is infeasible without throughput investment. Combined gain 15-65× per game; both techniques standard in the AlphaZero literature | 2026-05-06 |
| 6-002 acceptance amended — drop random-weight H2H strength claim; add wiring smoke | Random-weight 50-game H2H is statistically noisy and engine-bound (~3-4 hours on this hardware). Strength evidence belongs in 6-005 vs a trained baseline | 2026-05-06 |
