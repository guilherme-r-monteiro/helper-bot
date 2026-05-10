---
id: 6-002d
title: Blob-snapshot IPC throughput — make 6-007 episodes complete within minutes
status: backlog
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
