---
updated: 2026-05-09T17:00:00Z
mode: BUILD
phase: 6
---

## Current State

**Mode:** BUILD
**Active task:** none — 6-002b just closed (path B landed; default `snapshot_mode` flipped to `blob`); next up is 6-007 (1-hour stability run on gpu-host)
**Tasks in review:** none
**Phase:** 6 of 11 — MCTS + AlphaZero
**PRD status:** Approved (REQ-021 added 2026-05-06)
**Architecture status:** Approved (ADR-010 reflects path B closure-barrier limitation)
**Branch tip:** `feat/phase-6-search-time-game-model` (uncommitted: blob-snapshot path-B prune, parity-test re-spec, default-mode flip, task move)

## Resume Here

**Read first:** `docs/tasks/backlog/6-007-1hour-stability-run.md`. This is a long-soak
training task (REQ-014 gating). Execution belongs on **gpu-host** (RTX 4000 Ada via
`ssh gpu-host`, see global memory `gpu-host-wireguard.md` and
`project_training_target.md`) — local RTX 3050 is for development only.

**Before kicking off the run, on gpu-host:**

1. `git pull` the branch and confirm `python/configs/train.alphazero.yaml` is what you
   want to soak (review interleave settings, batch size, replay-buffer size).
2. Confirm pyenv Python 3.12 + nvm Node 22 are active, `uv sync` is clean, and
   `node/keyteki/server` builds (the bridge needs it).
3. Smoke a 5-minute version first (`--max-duration 300`) to catch import-time and config
   issues before committing 60 minutes of compute.
4. Kick off the real 1h run; tail logs to a known path under `python/runs/<timestamp>/`
   so the summary report can pick them up.

**6-002b commits/changes pending commit on this machine (newest first):**

- `node/src/bridge/blob-snapshot.js` — added `_pruneInertPrompts`, `hasActiveInertPrompt`
  export.
- `node/src/bridge/in-process-engine.js` — flipped `snapshot()` default to `MODE_BLOB`.
- `python/src/helperbot/infrastructure/adapters/headless_engine.py` — flipped default
  `snapshot_mode='blob'`; mode field now always sent.
- `node/test/integration/bridge/snapshot-mode-parity.test.js` — re-spec'd to assert path B
  guarantees (immediate hash equality + bounded follow-up parity window + 50-action
  no-throw budget).
- `docs/tasks/active/6-002b-...md` → `docs/tasks/completed/6-002b-...md` (closeout notes
  appended).

**Verify state with these commands:**

```bash
cd node && npm test
# Expected: 64/64

cd python && uv run pytest tests/unit -q --no-cov
# Expected: 422/422

cd python && uv run pytest tests/integration/infrastructure/adapters/test_blob_snapshot_*.py -v -m slow --no-cov
# Expected: 5/5
```

## What's Left for Phase 6

- **6-007** 1-hour stability training run on gpu-host (REQ-014 gating).
- **6-008** CHECKPOINT-alphazero-stable — verifies the 6-007 run cleared its bars.
- **6-009** determinization-sampler — independent improvement; can be done in parallel
  with the 6-007 soak if local dev wants to use the wait time.

## Last Session Summary

**What was done (2026-05-09 ~14:30 → 17:00 UTC):**

- Picked path B per user direction. Implemented `_pruneInertPrompts` that drops
  `HandlerMenuPrompt` instances with non-reconstructible handlers from all `GamePipeline`
  instances at restore time; the parent step (typically `ActionWindow`) re-prompts
  naturally.
- Exported `hasActiveInertPrompt(game)` so the parity test can advance the source engine
  past mid-prompt boundaries before snapshotting.
- Re-spec'd `snapshot-mode-parity.test.js` to match what path B actually guarantees:
  immediate post-restore hash equality, bounded follow-up parity window (15 actions),
  no-throw correctness over 50 follow-up actions. All 5 games now pass.
- Flipped default `snapshot_mode` to `blob` in both Node `InProcessEngine.snapshot` and
  Python `HeadlessEngineAdapter.__init__`.
- Closed `6-002b` and moved to `docs/tasks/completed/`.

**Test counts at session close:**
- Node: 64/64 (incl. 16/16 unit + 5/5 parity).
- Python unit: 422/422.
- Python slow blob integration: 5/5.
- Python headless integration regression set: 8/8 (no impact from the default flip).

**Why it stopped here:** 6-002b is closed; the next gate (6-007) is a long-running
training task that belongs on gpu-host, not the local dev machine.

## Blockers

- **6-007 must run on gpu-host** (RTX 4000 Ada, 32 cores, 62 GB) — local RTX 3050 is
  not the training target. Sync the branch over vpn0 and run there.
- Phase 6 closure-barrier limitations (closures with captured outer-scope free vars in
  card-definition selectors and prompt handlers) are documented as path B known
  limitations in the closeout notes; revisit only if MCTS evals reveal material cost.

## Recent Decisions

| Decision | Rationale | Date |
|---|---|---|
| Path B for closure barrier (drop active prompt + re-derive) | User-confirmed; simpler than path A's monkey-patch + re-queue. Mid-prompt restore loses the prompt; parent step re-prompts. Steady-state correctness preserved, which is the dominant case for MCTS rollouts. | 2026-05-09 |
| Default `snapshot_mode` = `blob` after path B lands | All gate tests green; blob path is now the production path. Replay path remains accessible via `mode='replay'` for cross-process bootstrap and as a correctness oracle in tests. | 2026-05-09 |
| Parity test re-spec'd to match path B guarantees | Original 200-action exact-parity assertion was incompatible with path B by design. New assertion: immediate hash equality + 15-action best-effort parity window + 50-action no-throw budget. | 2026-05-09 |
| Shallow-patch old ability instances rather than replace | Replacing `card.abilities.actions/reactions` with fresh instances broke pipeline contexts holding old refs. Shallow-patching keeps identity stable while restoring functionality. | 2026-05-09 |
| ADR-010: search-state snapshot strategy — true blob snapshot + batched MCTS | Action-replay restore makes per-game wall time 20-30 min on RTX 3050; bulk self-play infeasible without throughput investment. | 2026-05-06 |
