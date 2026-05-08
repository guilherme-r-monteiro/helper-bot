---
id: 6-003a
title: Phase 5 supervised warm-start checkpoint persisted at runs/warm-start
status: completed
phase: 6
prd-ref: REQ-004
created: 2026-05-06
updated: 2026-05-07
---

## Objective

Re-run the Phase 5 GPU PPO recipe and persist the resulting checkpoint to a stable path under `runs/warm-start/`, so 6-003 onwards can bootstrap AlphaZero self-play training from weights that already beat the random baseline. ADR-010 calls this out as the practical alternative to from-scratch AlphaZero on this hardware: random-prior MCTS extracts very little signal from search; supervised warm-start makes the priors useful within the first few self-play epochs.

## Context

### Read (required before starting)

- `docs/decisions/010-search-state-snapshot-strategy.md#decision` — why warm-start matters here
- `docs/tasks/completed/5-008-CHECKPOINT-training-works.md#empirical-findings-2026-05-06` — strength evidence and config that meets the bar (88% vs random)
- `python/configs/train.gpu-experiment.yaml` — the recipe to reproduce
- `python/src/helperbot/application/usecases/train_policy.py` — entry point invoked by `helperbot train`
- `python/src/helperbot/application/usecases/evaluate_bot.py` — used to verify the checkpoint reproduces the strength bar

### Write (every file that will change)

- `python/configs/train.warm-start.yaml` — copy of `train.gpu-experiment.yaml` with `runs_dir: runs/warm-start` and a `tag: warm-start-v1` field; deterministic `seed` documented in a header comment-equivalent (header is allowed in YAML — single-line description on first line is data, not a code comment)
- `runs/warm-start/checkpoint.pt` — symlink (or stable filename) to the final `.pt` produced by the run; gitignored content, but the path itself is the contract
- `runs/warm-start/manifest.json` — committed metadata: git commit, config hash, seed, eval result (wins/games), date; consumed by 6-003+ to verify the checkpoint matches what training expects
- `python/tests/integration/training/test_warm_start_manifest.py` — integration smoke: load `runs/warm-start/manifest.json`, load the checkpoint at the path it references, instantiate `PolicyValueNet`, run a single forward pass on a fixture observation, assert no NaNs and shapes match the manifest's network config
- `docs/runbooks/warm-start.md` — short runbook: how to re-produce the warm-start checkpoint from scratch (one command), how to verify it (one command), how long it takes on the host hardware

### Depends on

- 5-008 sign-off: confirmed the GPU recipe meets the ≥ 60% bar at 88% vs random

## Acceptance Criteria

- [ ] Running `cd python && uv run helperbot train --config configs/train.warm-start.yaml --seed 0` writes a final checkpoint inside `runs/warm-start/`; the run completes in under 10 minutes on RTX 3050 6 GB (5-008 measured ~2 minutes).
- [ ] `runs/warm-start/checkpoint.pt` exists and `runs/warm-start/manifest.json` exists; the manifest's `checkpoint_relative_path` resolves to the checkpoint file.
- [ ] Running `cd python && uv run helperbot evaluate --player-a checkpoint:runs/warm-start --player-b random --games 50 --seed 42 --deck-pool ../node/test/e2e/_fixtures/deck-a.json --bridge-script ../node/src/bridge/engine-bridge.js` reports ≥ 30 wins for player-a (60% lower bound; the actual recipe averages 88% so this is a conservative gate).
- [ ] `python/tests/integration/training/test_warm_start_manifest.py` passes — manifest loads, checkpoint loads, forward pass produces finite tensors of the expected shape.
- [ ] `runs/warm-start/manifest.json` contains the fields `{git_commit, config_hash, seed, network_config, wins, games, date_iso, checkpoint_relative_path}`.

## Verification

```bash
cd python && uv run helperbot train --config configs/train.warm-start.yaml --seed 0
```

Expected: training completes without error; `runs/warm-start/checkpoint.pt` and `runs/warm-start/manifest.json` are populated.

```bash
cd python && uv run helperbot evaluate \
  --player-a checkpoint:runs/warm-start \
  --player-b random --games 50 --seed 42 \
  --deck-pool ../node/test/e2e/_fixtures/deck-a.json \
  --bridge-script ../node/src/bridge/engine-bridge.js
```

Expected: at least 30/50 wins for player-a; exit 0.

```bash
cd python && uv run pytest tests/integration/training/test_warm_start_manifest.py -v
```

Expected: passes; exit 0.

## Notes

The 5-008 sign-off ran this recipe end-to-end and recorded 44/50 wins. This task is purely a persistence-and-contract task — no algorithmic work — so the bar is "reproduce 5-008 and write a stable manifest the rest of Phase 6 can read."

The 60% gate in the verification command is intentionally below the recipe's measured 88% so that random training noise does not flake the gate. If a fresh run drops below 60%, that is a real regression and should be investigated — not the gate that needs loosening.

`runs/warm-start/checkpoint.pt` is gitignored (large file). The manifest is committed. 6-003 onward consumes both via the `checkpoint:runs/warm-start` URI which already understands the directory layout.

## Review (2026-05-07)

**Result:** PASS

- `pytest tests/integration/training/test_warm_start_manifest.py -v` → 4/4 pass.
- Manifest at `python/runs/warm-start/manifest.json` reports 32/50 (64%) wins vs random with seed=42 over 50 games — exceeds the 60% strength gate.
- `pytest tests/ -q -m "not slow"` → 498 passed, 13 deselected, coverage 90.13%.
- Manifest schema includes the required `{git_commit, config_hash, seed, network_config, wins, games, date_iso, checkpoint_relative_path}` fields.
