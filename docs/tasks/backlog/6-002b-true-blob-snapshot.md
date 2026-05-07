---
id: 6-002b
title: True blob snapshot — replace action-replay restore with O(state) deserialize
status: backlog
phase: 6
prd-ref: REQ-004
created: 2026-05-06
updated: 2026-05-06
---

## Objective

Replace the action-replay implementation of the `snapshot/restore` RPC with a true blob snapshot — a self-describing JSON-style serializer that reads keyteki `Game` instance state and rehydrates it into an equivalent `Game` instance, re-attaching card abilities and prototype methods by class identity. This makes `restore` cost O(state size) instead of O(actions_from_root) and is the load-bearing change behind ADR-010 — bulk self-play training (6-006, 6-007) is infeasible on this hardware without it.

## Context

### Read (required before starting)

- `docs/decisions/010-search-state-snapshot-strategy.md` — strategy and success metrics
- `docs/decisions/009-search-time-game-model.md#decision` — RPC contract this task preserves
- `docs/tasks/completed/6-000-snapshot-restore-rpc.md` — original spike that landed action-replay
- `node/src/bridge/snapshot.js` — current action-replay snapshot blob shape
- `node/src/bridge/in-process-engine.js` — engine that hosts the `Game` instance and currently implements `applySnapshotToGame` via replay
- `node/src/bridge/engine-bridge.js` — RPC dispatcher
- `node/src/bridge/_seeded-random.js` — seeded RNG that must be snapshotted/restored to keep round-trips byte-equivalent
- `python/src/helperbot/infrastructure/adapters/headless_engine.py` — Python adapter that calls `snapshot` / `restore`

### Write (every file that will change)

- `node/src/bridge/blob-snapshot.js` — new module: `buildBlobSnapshot(game) -> blob`, `restoreFromBlob(blob) -> game`; constructor registry keyed by `__type__` tag; field whitelist per class; deterministic ordering for set/map serialization
- `node/src/bridge/snapshot.js` — add a `mode` field to dispatch between action-replay and blob; keep both code paths under a feature flag
- `node/src/bridge/engine-bridge.js` — `snapshot` / `restore` accept a `mode` param (default `replay` until gates pass; switch default to `blob` once stable)
- `node/src/bridge/in-process-engine.js` — wire `applySnapshotToGame` to the new blob path when `mode=blob`
- `node/test/unit/bridge/blob-snapshot.spec.js` — round-trip equivalence tests at action depths {0, 1, 25, 100, 250, 500}; cross-path equivalence (apply same actions to a `replay`-restored and a `blob`-restored game; assert identical state hash); restore wall-time micro-benchmark
- `node/test/integration/bridge/snapshot-mode-parity.spec.js` — drive 5 full games under each mode, assert identical state hashes after every action
- `python/src/helperbot/infrastructure/adapters/headless_engine.py` — accept `snapshot_mode` constructor arg; pass through to bridge calls
- `python/tests/integration/infrastructure/adapters/test_blob_snapshot_roundtrip.py` — Python-side smoke: `snapshot(g)` then `restore(blob)` then `state_hash` matches
- `python/tests/integration/infrastructure/adapters/test_blob_snapshot_latency.py` — latency table at action depths {0, 100, 400, 800}; assert p99 < 50 ms on host hardware; persist artifact `python/tests/integration/_artifacts/blob-snapshot-latency.json`

### Depends on

- 6-000: action-replay path remains the correctness oracle for cross-path parity tests
- 6-001: tree-reuse-with-cached-snapshots cache; this task must not break the ≤ 2N restore budget under blob mode

## Acceptance Criteria

- [ ] Given a `Game` instance after N applied actions, `state_hash(restore(snapshot(g, mode='blob')))` equals `state_hash(g)` for N in {0, 1, 25, 100, 250, 500} on the deck-a vs deck-b fixture (six fixtures, six exact equalities).
- [ ] Given the same seed, deck pair, and action sequence, a game restored via `mode='blob'` and a game restored via `mode='replay'` produce identical state hashes after every subsequent action across a 200-action drive (Node integration test).
- [ ] Restore wall time at action depth 500 is below 50 ms p99 over 100 trials on the host RTX 3050 (Python integration test, persisted artifact).
- [ ] Python `HeadlessEngineAdapter(snapshot_mode='blob')` round-trips a 250-action snapshot in under 100 ms p99 end-to-end (includes IPC).
- [ ] The action-replay path remains accessible via `snapshot_mode='replay'` and its existing tests still pass unchanged.
- [ ] No new direct imports between `node/src/bridge` and the keyteki source files beyond those already present in `in-process-engine.js`; the constructor registry is the only new coupling and is contained in `blob-snapshot.js`.

## Verification

```bash
cd node && npm test -- test/unit/bridge/blob-snapshot.spec.js
```

Expected: all round-trip equivalence tests pass; exit 0.

```bash
cd node && npm test -- test/integration/bridge/snapshot-mode-parity.spec.js
```

Expected: parity test passes for all 5 games; exit 0.

```bash
cd python && uv run pytest tests/integration/infrastructure/adapters/test_blob_snapshot_roundtrip.py tests/integration/infrastructure/adapters/test_blob_snapshot_latency.py -v -m slow
```

Expected: both files pass; latency artifact written to `python/tests/integration/_artifacts/blob-snapshot-latency.json` with p99 < 50 ms at all depths.

```bash
cd python && uv run pytest tests/ -q
```

Expected: full non-slow suite green; coverage ≥ 90% (Phase 5 baseline).

## Notes

The serializer must handle:

- Plain instance fields (numbers, strings, booleans, nulls)
- Arrays and plain objects (recurse)
- `Set` / `Map` (serialize as ordered arrays, deterministic key order)
- Class instances from the keyteki object graph (Player, Card, Effect, EffectEngine, GameRouter, etc.) — tag with `__type__` constructor name; rehydrate by looking up the constructor in a registry; assign instance fields without invoking the constructor
- Circular references (parent ↔ child links between `Game`, `Player`, `Card`) — track visited objects by identity; emit `__ref__` markers
- The seeded RNG state from `_seeded-random.js` (already snapshotted in the action-replay path)
- The `crypto.randomUUID` patch counter and `Math.random` patch state used to make replay byte-equivalent (also in the existing action-replay)

What it must NOT serialize:

- Function values (abilities, prompts, triggered effects) — these live on prototypes and on card definitions imported at module load; the rehydrator re-attaches them by class
- Card definitions (the static catalog) — referenced by id, looked up at restore time
- DOM/transport handles (none in the headless engine, but a guard is cheap insurance)

The cross-path parity test (`snapshot-mode-parity.spec.js`) is the load-bearing correctness check. If a field is missed, parity diverges within a few actions and the test fails loudly.

Once both gate suites pass, flip the default `snapshot_mode` to `blob` in a follow-up commit and update `docs/status.md`.
