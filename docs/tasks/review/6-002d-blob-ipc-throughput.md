---
id: 6-002d
title: Blob-snapshot IPC throughput — make 6-007 episodes complete within minutes
status: review
phase: 6
prd-ref: REQ-014
created: 2026-05-10
updated: 2026-05-10
---

## Objective

After 6-002c closed the closure-barrier, the 6-007 1-hour stability soak no
longer crashes — but it also produces zero `worker.episode_completed` events
in 35+ minutes at `simulations=16`, `workers=4`. Each MCTS expansion sends
4 IPC roundtrips (restore, apply_action, snapshot, close_game), and each
snapshot returns a multi-MB JSON blob. The bottleneck is bridge↔Python JSON
serialization, not engine logic. Bring per-move cost down so a typical
keyteki game completes within ~minutes, unlocking REQ-014's promotion bar.

## Context

### Read (required before starting)

- `node/src/bridge/blob-snapshot.js` — `buildBlobSnapshot` writes the entire
  realized graph as JSON; `restoreFromBlob` ingests it.
- `node/src/bridge/in-process-engine.js` — `snapshot` / `restore` /
  `apply_action` IPC entry points.
- `python/src/helperbot/infrastructure/adapters/headless_engine.py` —
  `snapshot` / `restore` / `apply_action` / `_await_event` (~ line 192).
- `python/src/helperbot/infrastructure/policies/mcts_policy.py` — `_make_expand_fn`
  (~line 142): per expand, restore + apply + snapshot + discard.
- `python/tests/integration/_artifacts/blob-snapshot-latency.json` — existing
  micro-bench snapshot/restore p50/p99.
- 6-002c closure-barrier fixes (already shipped) — three commits on this branch.

### Write (every file that will change)

Likely *one or both* of:

- A profiling script under `python/tests/integration/profile_blob_ipc.py`
  that drives a real game through 50 actions, measures wall time spent in
  each of {restore, apply_action, snapshot, close_game} round-trip, and
  reports a histogram + p50/p99 + blob byte size at each depth.
- `node/src/bridge/blob-snapshot.js` and/or
  `python/src/helperbot/infrastructure/adapters/headless_engine.py` — the
  optimization itself, scoped after profiling. Candidates: msgpack/protobuf
  framing, compact int-keyed nodes, structural sharing across MCTS expansions
  by passing a snapshot ref instead of a full blob.

### Depends on

- 6-002b (path B prompt prune) — landed.
- 6-002c phase-1/2/3 (closure-barrier) — landed in this branch.
- 6-001 / 6-002 (MCTS implementation).

## Acceptance Criteria

- [ ] Profile script reports per-roundtrip p50 and p99 (ms) and snapshot
      blob byte size at action depths {0, 50, 100, 200, 300}, written to
      `python/tests/integration/_artifacts/blob-ipc-profile.json`.
- [ ] After optimization, a fresh 1-hour soak with
      `train.alphazero.1h-stability.yaml` (16 sims, 4 workers) emits at
      least 100 `worker.episode_completed` events in metrics.jsonl.
- [ ] Game-completion error rate stays at 0 (regression of 6-002c).
- [ ] At least 1 `network.promoted` event observed in the 1-hour window.
- [ ] No regression on existing Node 77/77 + Python 462/462 test suites.

## Verification

```bash
cd python && uv run python tests/integration/profile_blob_ipc.py
```

Expected: artifact written; p99 snapshot < 200 ms at depth 200.

```bash
ssh gpu-host 'bash /tmp/run-6-007.sh'
# wait 1h, then:
ssh gpu-host 'M=/root/helper-bot/python/runs/alphazero-1h-stability/$(ls -1t /root/helper-bot/python/runs/alphazero-1h-stability/ | head -1)/metrics.jsonl; grep -c worker.episode_completed $M; grep -c network.promoted $M'
```

Expected: `episode_completed >= 100`, `network.promoted >= 1`, zero
`worker.error` events.

## Notes

The diagnosis transcript (this session) confirmed:

- 4 workers each ~50% CPU continuously for 35 min, all stuck in
  `MctsPolicy.expand → snapshot → _await_event`.
- The bridge node process is also CPU-active but spending most of its
  time in V8 GC (`munmap`/`mmap` dominate the syscall profile).
- GPU stays at 0% the whole time — the workers never get out of IPC
  long enough to dispatch a network forward pass.

This is not a closure-barrier bug; this is throughput. The most promising
levers in order of expected effort:

1. **Skip snapshot blob serialization across the IPC for unchanged subgraphs.**
   Today every `snapshot()` call rebuilds the entire realized graph as JSON.
   For an MCTS expand, the only state delta vs. the parent snapshot is the
   single applied action. A delta-encoded snapshot or an opaque server-side
   handle would cut the blob to KB instead of MB.
2. **Switch JSON framing to msgpack** — same shape, ~3-5× faster parse,
   smaller wire size. Low-risk if both ends move together.
3. **Process-local snapshot cache.** The bridge already has the realized
   game tree in memory; emitting an opaque ID and caching by ID would let
   restore() skip JSON parsing entirely on the same process.

## Implementation (2026-05-10)

Picked lever #3 (opaque server-side snapshot handle) — the smallest viable
change that eliminates the JSON serialize/parse cost on both sides without
disturbing the existing blob format.

### Wire-level changes

- `node/src/bridge/in-process-engine.js`: added `_snapshotCache` (Map keyed by
  `snap-N`), `snapshot(gameId, {mode:'handle'})` that builds the blob and
  stashes it server-side, returning a thin `{mode:'ref', handle_id}` envelope.
  `restore()` auto-detects `{mode:'ref'}` and resolves through
  `resolveSnapshotRef` before calling existing `_restoreFromBlob`.
  New `releaseSnapshot(handleId)` evicts.
- `node/src/bridge/engine-bridge.js`: added `release_snapshot` IPC command
  handler. `handleScrubSnapshot` now resolves refs server-side, scrubs the
  resolved blob, caches the result, and returns a new ref of the same kind
  (refs stay refs, full blobs stay full blobs).
- `node/src/bridge/messages.js`: added `RELEASE_SNAPSHOT` command +
  `SNAPSHOT_RELEASED` event + `isReleaseSnapshotCommand` validator.

### Python adapter changes

- `python/.../headless_engine.py`: accept `snapshot_mode='handle'` alongside
  `'blob'` and `'replay'`. The existing `snapshot()` path is unchanged on the
  wire (still sends `mode: <self._snapshot_mode>`); when the bridge returns a
  ref the adapter just passes the small payload through as opaque bytes.
  Added `release_snapshot(blob)` that decodes the bytes and only fires the
  IPC frame when the payload is a ref (no-op for blob/replay modes).

### MCTS policy changes

- `python/.../mcts_policy.py`: wrapped the simulation body in try/finally and
  added `_release_tree_snapshots(root)` that walks the search tree and calls
  `engine.release_snapshot(node.snapshot_blob)` if the engine exposes that
  method. The walk is duck-typed so blob-mode adapters keep working unchanged.

### Training wiring

- `python/.../cli/train_cmd.py`: `build_headless_engine_factory` now defaults
  to `snapshot_mode='handle'` so every worker spawned for 6-007 benefits.
  The orchestrator-side `engine` (used only for one-off setup and eval) keeps
  the safer default — PlayTimeMctsPolicy still parses the blob in Python
  during eval and is not yet wired for handle mode (see follow-up below).

### Tests added

- `node/test/unit/bridge/blob-snapshot-handle.test.js` (5 tests): ref shape,
  cached-restore parity vs source, multi-restore from the same ref,
  release semantics, apply-action does not mutate the cached blob.
- `python/tests/integration/.../test_mcts_snapshot_modes.py` (2 tests):
  blob-mode vs handle-mode MCTS visit counts are byte-equivalent on the same
  seed; release_snapshot evicts the cache (post-release restore fails).

### Profile script + artifact

- `python/tests/integration/profile_blob_ipc.py` drives a real game to
  depths {0, 50, 100, 200, 300} and reports per-stage (restore / apply /
  snapshot / close) and per-roundtrip p50/p99 plus blob byte sizes. Switch
  modes via `--snapshot-mode {blob,handle}`.
- Artifacts written: `_artifacts/blob-ipc-profile.json` (handle mode,
  canonical) and `_artifacts/blob-ipc-profile-baseline-blob.json` (legacy).

### Measured result (local RTX 3050 box, 20 trials per depth)

| depth | blob p50/p99 (ms) | handle p50/p99 (ms) | blob bytes (parent) | ref bytes |
| ----- | ----------------- | ------------------- | ------------------- | --------- |
| 0     | 95.9 / 118.5      | 32.8 / 47.7         | 1 049 694           | 35        |
| 50    | 100.6 / 111.9     | 31.7 / 39.5         | 1 098 979           | 36        |
| 100   | 104.2 / 112.5     | 33.8 / 43.4         | 1 146 346           | 36        |
| 200   | 107.6 / 121.8     | 36.5 / 56.7         | 1 169 721           | 36        |
| 300   | 115.7 / 135.1     | 36.6 / 40.4         | 1 252 091           | 36        |

That's a ~3× speedup per MCTS expand and the gap widens with depth (blob mode
scales with game state size; handle mode is flat). At `simulations=16` this
turns each move from ~1.7 s into ~0.55 s of IPC, which is the gating bar for
6-007 making 100+ episodes in an hour.

### Test counts at completion

- Node: 82/82 (was 77; +5 new in blob-snapshot-handle.test.js).
- Python unit: 462/462 (unchanged).
- Python integration policies: 7/7 (4 PlayTime + MCTS smoke + 2 new
  snapshot-mode parity).
- Python integration adapters: 9/9.
- import-linter: 2/2 kept.

### gpu-host verification — pending

The 6-007 1-hour soak on gpu-host has not been re-run yet. The
verification commands in this task file still apply; sync the branch and
re-run `bash /tmp/run-6-007.sh` once the changes are pushed.

### Follow-up filed

- PlayTimeMctsPolicy still inspects the snapshot blob in Python to compute
  determinization constraints (`constraints_from_blob_dict`). With handle
  mode the small ref envelope does not carry that data. For 6-009d's
  50-game strength test we will either (a) construct a separate blob-mode
  adapter for play-time only, or (b) add an `extract_constraints` IPC that
  returns just the small constraints payload. Not gating for 6-007.
