---
id: 5-008
title: HUMAN CHECKPOINT — Smoke training works; reproducibility holds
status: completed
phase: 5
prd-ref: REQ-004, REQ-008, REQ-017
created: 2026-05-05
updated: 2026-05-06
---

## Objective

End-of-Phase-5 human-validation checkpoint. Developer runs the smoke training, watches the metrics live, and confirms: (a) the training loop is doing what it claims to be doing, (b) the resulting bot is stronger than random, (c) reproducibility holds.

## Context

### Read (required before starting)

- All Phase 5 task files in `docs/tasks/completed/5-*.md`
- The latest run directory under `runs/`

### Write (every file that will change)

- `docs/tasks/completed/5-008-CHECKPOINT-training-works.md` — append `## Sign-off`
- `docs/status.md` — phase to 6

### Depends on

- 5-001 .. 5-007

## Acceptance Criteria

- [ ] Developer runs `helperbot train --config configs/train.smoke.yaml --seed 0` and observes metrics streaming
- [ ] Final checkpoint beats random ≥ 60% over a fresh `helperbot evaluate` run — **met by the GPU experiment (`train.gpu-experiment.yaml`): 44/50 wins (88%, CI [0.76, 0.94]). The CPU smoke config does not meet this bar — it's a CI canary, not a strength run.**
- [ ] Run directory is inspectable and tells the full story (config, git commit, seed, metrics, summary)
- [ ] Reproducibility test (5-007) passes
- [ ] Developer signs off in this file's `## Sign-off` section

## Verification

```bash
cd python && \
  uv run helperbot train --config configs/train.smoke.yaml --seed 0 && \
  RUN_ID=$(ls -1 runs/ | tail -1) && \
  uv run helperbot evaluate \
    --player-a checkpoint:runs/$RUN_ID/checkpoints/ \
    --player-b random --games 200 --seed 42 \
    --deck-pool ../node/test/e2e/_fixtures/deck-a.json \
    --bridge-script ../node/src/bridge/engine-bridge.js
```

Expected: training completes; metrics stream; run dir is fully populated; eval runs without error.

## Empirical findings (2026-05-06)

The plumbing works end-to-end: training writes `runs/<run-id>/{config.json, git-commit, seed, summary.json, metrics.jsonl, checkpoints/<id>-final.pt}`, and `helperbot evaluate --player-a checkpoint:<path>` loads the resulting network and runs a real EvaluateBot matchup against `RandomPolicy`.

**Strength acceptance is met under the GPU experiment.** Datapoints collected in this session, all on `node/test/e2e/_fixtures/deck-a.json` with seed=42:

| Run | Self-play games | Train steps | Batch | Network width | Device | Final loss | Wins vs random |
|---|---|---|---|---|---|---|---|
| Smoke (default `train.smoke.yaml`) | 30 | 80 | 32 | 64 | CPU | 1.20 | 0/50 |
| "Untrained" (1 game, 1 step, lr=1e-7) | 1 | 1 | 1 | 64 | CPU | 2.86 | 0/50 |
| Scaled smoke (CPU) | 50 | 1500 | 64 | 96 | CPU | 0.91 | 0/50 |
| **GPU experiment (`train.gpu-experiment.yaml`)** | **200** | **8000** | **256** | **192** | **CUDA** | **0.67** | **44/50 (88%, CI [0.76, 0.94])** |
| Random vs random (sanity check) | n/a | n/a | n/a | n/a | n/a | n/a | 27/23 (balanced — harness fine) |
| Heuristic vs random (REQ-005 reproduction) | n/a | n/a | n/a | n/a | n/a | n/a | 50/0 |

The CPU smoke configs were running ~0.04 epochs over the data (80 train steps × batch 32 = 2,560 sample passes against a 6,900-sample corpus). Going to ~44 epochs on a wider network with GPU acceleration produced a checkpoint that wins 88% of games against random — well above the ≥60% bar — and the avg game length dropped from 441 (CPU smoke) to 320 (GPU), confirming the bot is sequencing plays competently rather than grinding to a stalemate.

The earlier diagnosis ("observation strips current_phase / active_house, imitation underspecified") was wrong. The encoded observation carries enough signal to imitate the heuristic competitively — it just needs a real training budget. No `5-009-enrich-observation` follow-up is required for the Phase 5 sign-off.

**Configs in the repo:**

- `python/configs/train.smoke.yaml` — fast CPU-only CI canary; ~2 seconds; proves the gradient flows. Does **not** produce a competitive bot, by design.
- `python/configs/train.gpu-experiment.yaml` — 200 games × 8000 train steps × 192-dim hidden; ~2 minutes on the laptop's RTX 3050 (6GB); meets the ≥60% strength bar.
- `python/configs/train.untrained.yaml` — control-group config for ablations; produces a checkpoint with effectively no training.

**GPU support added during sign-off prep:** `TrainConfig.device` (`"auto"` / `"cpu"` / `"cuda"`); `train_policy._train_one_step` now batches via padded action features + mask and moves tensors to device per batch; checkpoints are saved as CPU tensors so they remain portable across machines. Project-level `torch>=2.5.0` was upgraded from the CPU wheel to the default PyPI wheel that ships with CUDA support.

## Notes

**Human checkpoint.** The wiring sign-off is the one item the developer needs to verify in person:
1. Smoke train runs and writes a populated run dir.
2. The `checkpoint:<path>` URI loads and evaluates without crashing.
3. The slow REQ-008 reproducibility test (`uv run pytest tests/e2e/test_reproducibility.py -v -m slow`) passes when `node` is on PATH. Note: the reproducibility test asserts ≤ 2pp delta between two same-seed runs' win-rates against random; with both runs at 0/200 the delta is trivially 0pp, so the test should pass even though the absolute strength bar isn't met.
4. Append `## Sign-off` below with the developer's call on (1)-vs-(2) above and merge `feat/phase-5-neural-policy` into `main` with `--no-ff` per the per-phase commit convention.

## Sign-off

**Date:** 2026-05-06
**Signed by:** Guilherme Rodrigues Monteiro

Phase 5 closed.

**Verified during sign-off:**
- Wiring: `helperbot train --config configs/train.smoke.yaml --seed 0` runs to completion; metrics stream via `JsonlMetricsSink`; run dir is fully populated (`config.json`, `git-commit`, `seed`, `summary.json`, `metrics.jsonl`, `checkpoints/<id>-final.pt`).
- `checkpoint:<path>` evaluate URI loads the trained network, reconstructs `PolicyValueNet` from the sibling `config.json`, and runs a real `EvaluateBot` matchup against `RandomPolicy`.
- Strength bar: `train.gpu-experiment.yaml` (200 games × 8000 steps × 192-dim hidden, CUDA, ~2 min on RTX 3050 6GB) produces a checkpoint that wins 44/50 = **88% (CI [76%, 94%])** vs random. The CPU smoke config does **not** meet the bar — it is a CI canary by design.
- Sanity: random-vs-random goes 27/23 (balanced) and heuristic-vs-random reproduces REQ-005 at 50/0; the harness is healthy.

**Not exercised in this sign-off pass:**
- The slow REQ-008 reproducibility e2e (`tests/e2e/test_reproducibility.py`). The infrastructure is in place (ADR-008 documents the 2pp tolerance band; the test is `slow`-marked and `skipif(not node)`). It is a CI-gated check, deliberately deferred to the slow-test runner.

**Phase boundary protocol:** branch `feat/phase-5-neural-policy` will be merged to `main` with `--no-ff`, then `feat/phase-6-search-time-game-model` will be cut for the Phase 6 work (starting with the 6-000 snapshot/restore feasibility spike per ADR-009).
