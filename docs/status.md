---
updated: 2026-05-10T18:45:00Z
mode: BUILD
phase: 6
---

## Current State

**Mode:** BUILD
**Active task:** none — 6-002d (blob-IPC throughput) shipped and moved to review.
**Tasks in review:** 6-009b, 6-009c, 6-006b, 6-002c, 6-002d; 6-006 (older, unchanged)
**Phase:** 6 of 11 — MCTS + AlphaZero
**PRD status:** Approved (REQ-021 added 2026-05-06)
**Architecture status:** Approved (ADR-010 reflects path B closure-barrier limitation)
**Branch tip:** `feat/phase-6-search-time-game-model` — uncommitted: server-side
opaque snapshot handle (Node + Python), MCTS policy release path, profile
script + artifacts, parity tests, training factory default flipped to
`snapshot_mode='handle'`. Ready to commit.

## Resume Here

Commit the 6-002d work, push to `gpu-host`, and re-run the 1-hour
6-007 soak. The opt is in: `build_headless_engine_factory` now defaults
to `snapshot_mode='handle'`, so each self-play worker picks up the 3×
speedup automatically.

```bash
cd .
git add docs/tasks/review/6-002d-blob-ipc-throughput.md \
        docs/status.md \
        node/src/bridge/in-process-engine.js \
        node/src/bridge/engine-bridge.js \
        node/src/bridge/messages.js \
        node/test/unit/bridge/blob-snapshot-handle.test.js \
        python/src/helperbot/infrastructure/adapters/headless_engine.py \
        python/src/helperbot/infrastructure/policies/mcts_policy.py \
        python/src/helperbot/infrastructure/cli/train_cmd.py \
        python/tests/integration/profile_blob_ipc.py \
        python/tests/integration/infrastructure/policies/test_mcts_snapshot_modes.py \
        python/tests/integration/_artifacts/blob-ipc-profile.json \
        python/tests/integration/_artifacts/blob-ipc-profile-baseline-blob.json
# Then: git commit, push gpu-host, ssh gpu-host 'bash /tmp/run-6-007.sh'
```

The soak's acceptance bars are unchanged: ≥100 `worker.episode_completed`
events in the 1-hour window, ≥1 `network.promoted`, zero `worker.error`.

## What's Left for Phase 6

- **6-006b** ✅ Periodic checkpoint + resume — shipped (in review).
- **6-002c** ✅ closure-barrier — shipped (in review).
- **6-002d** ✅ blob-IPC throughput — local profile shows ~3× speedup at all
  depths (100 ms → 32 ms per MCTS expand); awaits gpu-host soak validation.
- **6-007** 1-hour stability training run on gpu-host (REQ-014 gating).
  Closure-barrier and IPC throughput both closed locally; ready to retry.
- **6-008** CHECKPOINT-alphazero-stable — verifies the 6-007 run cleared bars.
- **6-009** ↳ split into:
  - **6-009a** ✅ determinization sampler.
  - **6-009b** ✅ blob determinization scrubber (in review).
  - **6-009c** ✅ PlayTimeMctsPolicy + non-cheating runtime audit (in review).
  - **6-009d** 50-game strength test on gpu-host (closes original 6-009).
    Note: PlayTimeMctsPolicy needs an `extract_constraints` IPC or a
    blob-mode side-channel to operate efficiently with handle-mode adapters.

## Last Session Summary

**What was done (2026-05-10 17:45 → 18:45 UTC, 6-002d shipped locally):**

- Built `python/tests/integration/profile_blob_ipc.py` — drives a real game
  to depths {0, 50, 100, 200, 300} and measures per-stage and per-roundtrip
  cost. Baseline confirmed: each MCTS expand is ~100 ms wall, with ~50 ms
  in `restore` and ~45 ms in `snapshot` over 1 MB JSON blobs; `apply_action`
  is sub-ms. The IPC JSON serialize/parse is the cost.
- Implemented an **opaque server-side snapshot handle** in the Node bridge:
  - `InProcessEngine._snapshotCache` Map keyed by `snap-N`.
  - `snapshot(gameId, {mode:'handle'})` returns a thin
    `{mode:'ref', handle_id}` envelope; bridge keeps the full blob.
  - `restore()` auto-detects refs and resolves through `resolveSnapshotRef`.
  - `releaseSnapshot(handleId)` evicts the cache entry.
  - `handleScrubSnapshot` resolves refs server-side, scrubs the resolved
    blob, caches the result, and returns a new ref of the same kind.
  - New `release_snapshot` IPC command + `SNAPSHOT_RELEASED` event.
- Wired Python adapter: `snapshot_mode='handle'` is now a valid option; the
  adapter passes ref envelopes through as opaque small bytes. New
  `release_snapshot(blob)` method is a no-op for non-ref payloads.
- Updated `MctsPolicy.select_action` to wrap simulation body in try/finally
  and walk the tree post-search calling `engine.release_snapshot(blob)` on
  each node's `snapshot_blob`. Duck-typed so blob-mode adapters keep working.
- Flipped `build_headless_engine_factory` default to
  `snapshot_mode='handle'` so workers pick up the speedup automatically.
- Tests added:
  - `node/test/unit/bridge/blob-snapshot-handle.test.js` (5 tests, all pass)
    covering ref shape, parity with source, multi-restore from one ref,
    release semantics, immutability of cached parent on child apply_action.
  - `python/.../test_mcts_snapshot_modes.py` (2 tests, both pass):
    blob-mode vs handle-mode MCTS visits are byte-equivalent on the same
    seed; release_snapshot evicts the cache (post-release restore fails).
- Profile artifacts written to `python/tests/integration/_artifacts/`:
  `blob-ipc-profile.json` (handle, canonical) and
  `blob-ipc-profile-baseline-blob.json` (blob, baseline).

**Measured speedup (local, 20 trials per depth):**

| depth | blob p50/p99 (ms) | handle p50/p99 (ms) |
| ----- | ----------------- | ------------------- |
| 0     | 95.9 / 118.5      | 32.8 / 47.7         |
| 50    | 100.6 / 111.9     | 31.7 / 39.5         |
| 100   | 104.2 / 112.5     | 33.8 / 43.4         |
| 200   | 107.6 / 121.8     | 36.5 / 56.7         |
| 300   | 115.7 / 135.1     | 36.6 / 40.4         |

Gap widens with depth (blob mode scales with state size; handle is flat).

**Test counts at session close:** Node 82/82 (was 77; +5 handle tests);
Python unit 462/462; integration policies 7/7 (MCTS smoke + 4 PlayTime + 2
new snapshot-mode parity); integration adapters 9/9; import-linter 2/2.

**Why it stopped here:** Local validation is complete; the only remaining
acceptance bar (≥100 episodes in a 1-hour soak) needs gpu-host. Stopping
to let the user commit and trigger the remote run.

## Blockers

- **6-007 verification needs gpu-host.** All bars except the soak itself
  are met locally. Push the branch and re-run the 1-hour soak.
- **PlayTimeMctsPolicy still requires the full blob in Python.** Filed as
  follow-up inside `6-002d` task notes. Not gating for 6-007 (which uses
  `MctsPolicy` directly), but will need to be addressed before 6-009d's
  50-game strength test runs in handle mode.

## Recent Decisions

| Decision | Rationale | Date |
|---|---|---|
| 6-002d: opaque server-side snapshot handle (not msgpack, not delta) | Cheapest lever that eliminates the 1 MB JSON serialize/parse on both sides without touching the wire format or the blob schema. 3× speedup measured locally. | 2026-05-10 |
| `MctsPolicy._release_tree_snapshots` runs in finally; duck-types on `engine.release_snapshot` | Keeps blob-mode adapters working unchanged; handle-mode prevents unbounded bridge-side cache growth during search. | 2026-05-10 |
| `build_headless_engine_factory` defaults to `snapshot_mode='handle'` | 6-007 self-play workers are the hot path; flipping the default makes the speedup automatic and the orchestrator-side `engine` (used only for eval setup) still gets the safer blob default. | 2026-05-10 |
| PlayTimeMctsPolicy stays on blob mode for now | It parses the snapshot blob in Python to derive determinization constraints; handle mode's small ref envelope does not carry that data. Filed an `extract_constraints` follow-up rather than blocking 6-007 on it. | 2026-05-10 |
| PlayTimeMctsPolicy composes MctsPolicy (no fork) | Avoids duplicating eval logic; ensemble loop wraps inner select_action with scrub-restore-restore-close. Inner `mcts-search-N` handles cleaned by try/finally bugfix. | 2026-05-09 |
