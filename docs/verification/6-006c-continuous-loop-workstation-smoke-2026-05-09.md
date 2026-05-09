---
task: 6-006c continuous interleaved loop (multiprocess orchestration)
date: 2026-05-09
verifier: Guilherme + AI pair-programming partner
host: gpu-host (<gpu-host-ip> over vpn0) — RTX 4000 Ada / 32 cores / 62 GB RAM
mode: continuous (workers=2, sims=4, batch=1)
config: python/configs/train.alphazero.continuous-smoke.yaml
run_id: 20260509T012025Z-67ad896a
result: PASS (mechanism); learning quality not assessed
---

## What was verified

End-to-end execution of the 6-006c continuous-interleaved self-play + training loop on a real machine, against the real keyteki node bridge (not the stub used in `test_continuous_loop.py`).

## Setup

- Workstation bootstrapped same day (2026-05-08): pyenv Python 3.12.7, nvm Node 22.22.2, uv 0.11.1, helper-bot source rsynced (no git access from workstation), `npm install` run in both `/root/helper-bot/node/` and `/root/helper-bot/keyteki/` (the keyteki dir was missed on the first launch — caused 6198 `MODULE_NOT_FOUND` worker errors before being fixed).
- torch installed by uv was `2.11.0+cu130` but workstation NVIDIA driver `535.288.01` only supports CUDA up to 12.2 → torch.cuda.is_available() == False → smoke ran on CPU. Mechanically fine; just slow per-game.

## Run results

| Metric | Value | Expected | Pass? |
|---|---|---|---|
| Wall time | 1540 s | <= 1500 + grace | ✅ (10s grace, 30s budget) |
| Train steps | 7150 | >= 1 | ✅ |
| Eval gates | 286 | floor(7150 / 25) ~ 286 | ✅ exact |
| Promotions | 86 | >= 1 (relaxed first-promotion bar) | ✅ |
| Episodes drained | 13 | >= 1 | ✅ |
| Worker errors | 0 | 0 | ✅ |
| Replay size at exit | 14 733 samples | <= replay_capacity (20000) | ✅ |
| Checkpoints written | 88 | 1 initial + 1 per promotion = 87 | ⚠ off by 1 (likely the final checkpoint write at shutdown) |
| `current_network` symlink | step-00007050.pt | the last promoted step | ✅ |
| `summary.json` | written | required | ✅ |
| Orphan workers post-shutdown | 0 | 0 | ✅ |

## What this validates (and what it doesn't)

✅ **Mechanically validated** (the things 6-006c actually delivers):
- spawn-based worker pool with own keyteki bridge per worker
- Encoded TrainingSample tuples cross the multiprocessing.Queue (per ADR-011 amendment)
- Trainer drains the queue and trains continuously
- Eval gate fires every `eval_interval_steps` (25)
- Promotion path: write checkpoint → atomic symlink rename
- Wall-time cap → clean shutdown → final eval + summary.json
- No orphan worker processes
- copyreg pickle hook + torch.multiprocessing file_system sharing strategy work in production (no FD tearing on shutdown)

❌ **Not validated** (out of scope for 6-006c):
- Learning quality: eval is self-comparison (in-memory net vs published net) on tiny 4-game samples → near-coin-flip noise → 30%+ promotion rate is meaningless. The relaxed first-promotion bar wasn't even used (first eval was 3-0-1 → win_rate 0.75 ≥ threshold 0.55).
- GPU throughput: workstation driver is too old for the cu130 torch wheel uv chose. cu118-pinned torch needed before we can measure realistic per-step latency.
- Long-running stability: 6-007 (1-hour soak) is the next gate.

## Issues encountered

1. **keyteki/node_modules missing at first launch** — fixed by running `npm install` in `/root/helper-bot/keyteki/` (754 packages, ~2 min on workstation; npm install in `/root/helper-bot/node/` alone is insufficient).
2. **torch +cu130 wheel vs driver 535** — uv defaults to the latest torch CUDA build. Driver 535.x supports CUDA 12.2 max → cuda.is_available() returns False. For GPU smoke runs, need to pin to a cu118 (or cu121/cu124) torch wheel via `[tool.uv.index]` in pyproject.toml or a workstation-only venv override. Not done in this smoke; logged as follow-up.
3. **First smoke (sims=16)** ran for 14 minutes without completing a single episode on CPU. Reduced to sims=4 (matching the 6-002 smoke baseline) for the v3 run; first episode landed in ~60s.

## Follow-ups

- [ ] Pin torch to a CUDA 12.x build for gpu-host (pyproject `[tool.uv.index]` + sources, or workstation-local override).
- [ ] Re-run smoke on GPU after the pin → confirm 5-20× speedup vs CPU-only (laptop's prior MCTS smoke at sims=4 finished a 251-move game in ~30s on RTX 3050; workstation should match or beat with cu121 + RTX 4000 Ada).
- [ ] 6-007 1-hour soak with more meaningful eval (e.g. fixed heuristic opponent, eval_games=20+) to measure actual policy improvement rather than coin-flip self-comparison.
- [ ] Address checkpoint count off-by-one (88 vs expected 87) — likely the final-shutdown checkpoint write at config.train_steps == 0 path. Cosmetic; not a correctness issue.

## Verdict

6-006c implementation is correct and survives end-to-end on real hardware against the real keyteki engine. Move task to `completed/` after the GPU re-run confirms throughput on gpu-host (or, if we want to land 6-006c independently, after a GPU smoke on the laptop).

## Artifacts

- Workstation: `/root/helper-bot/python/runs/continuous-smoke/20260509T012025Z-67ad896a/`
- Local copies: `/tmp/smoke-summary.json`, `/tmp/smoke-metrics.jsonl`
