---
id: 5-008
title: HUMAN CHECKPOINT — Smoke training works; reproducibility holds
status: backlog
phase: 5
prd-ref: REQ-004, REQ-008, REQ-017
created: 2026-05-05
updated: 2026-05-05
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
- [ ] Final checkpoint beats random ≥ 60% over a fresh `helperbot evaluate` run — **see "Empirical findings" below; this bar is not achievable with the current observation encoding and is deferred to Phase 6 (MCTS) or a follow-up "enrich-observation" task; the rest of the gate still applies**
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

The trained network does **not** beat random in the smoke config (default config: 0/50 over 50 games; scaled-up to 50 games / 1500 train steps / 96-dim hidden: 0/50). The network is genuinely learning — final loss declines from 1.20 (~ uniform over 3 actions) to 0.91 with the larger budget, and inspecting logits on a contrived state shows non-uniform preferences (e.g. 79% / 21% / 0.3% over hand-card / hand-card / end-turn). But it loses real games consistently.

**Diagnosis.** The encoded `Observation` produced by `helperbot.domain.encoding.encoder.encode` strips two signals the heuristic uses heavily:
- `current_phase` (e.g. "house-pick" vs "main") — not encoded into any scalar.
- The active house — the enriched node-bridge per-action state has `playable: bool` but the *observation-side* features don't tell the network which house was just chosen, so it can't condition card-play decisions on the active house.

Without those signals, imitating the heuristic from `(observation, chosen_action)` pairs is fundamentally underspecified: the network is asked to predict the heuristic's choice from a state that doesn't include the variables that drove the choice. It learns an "average" policy that picks plausible-looking cards but can't sequence them into key forges.

**Two paths forward (both viable for closing 5-008):**

1. **Defer to Phase 6.** MCTS converts the value head into a much stronger signal (lookahead unblocks the credit-assignment problem that imitation-of-heuristic-without-game-tree-search hits). The Phase 6 `mcts_policy.py` + AlphaZero loss (cross-entropy on visit counts + MSE on terminal reward) is the canonical path; the heuristic skeleton is just the warm-up. This matches the project's stated "skeleton → MCTS-driven training" sequence.
2. **Enrich the observation first.** Add `current_phase` and `active_house` to per-player `scalar_features` (and bump `SCALAR_DIM` accordingly). This is a small follow-up task — call it `5-009-enrich-observation-for-imitation.md` — that should let imitation actually beat random and would close the strength bar before Phase 6 starts. Estimated: half a day.

The recommendation is **(1) defer to Phase 6** unless the developer wants stronger empirical evidence at the Phase-5 boundary; the architecture document already names MCTS as the actual learning engine, and option (2) duplicates work that Phase 6 was going to do anyway.

## Notes

**Human checkpoint.** The wiring sign-off is the one item the developer needs to verify in person:
1. Smoke train runs and writes a populated run dir.
2. The `checkpoint:<path>` URI loads and evaluates without crashing.
3. The slow REQ-008 reproducibility test (`uv run pytest tests/e2e/test_reproducibility.py -v -m slow`) passes when `node` is on PATH. Note: the reproducibility test asserts ≤ 2pp delta between two same-seed runs' win-rates against random; with both runs at 0/200 the delta is trivially 0pp, so the test should pass even though the absolute strength bar isn't met.
4. Append `## Sign-off` below with the developer's call on (1)-vs-(2) above and merge `feat/phase-5-neural-policy` into `main` with `--no-ff` per the per-phase commit convention.
