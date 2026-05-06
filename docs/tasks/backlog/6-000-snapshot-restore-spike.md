---
id: 6-000
title: Engine snapshot/restore feasibility spike (Phase 6 gate)
status: backlog
phase: 6
prd-ref: REQ-004
created: 2026-05-06
updated: 2026-05-06
---

## Objective

Time-boxed (≤ 1 week) feasibility spike to determine whether keyteki's `Game` object can be cleanly serialized and restored, gating the rest of Phase 6. Per ADR-009, the entire Phase 6 implementation plan (PUCT MCTS for self-play and play-time search) depends on the engine bridge exposing a `snapshot(handle) -> blob` / `restore(blob) -> handle` RPC. If the spike succeeds, Phase 6 commits to **Path A** (engine-backed MCTS via snapshot/restore). If it surfaces unbounded problems, Phase 6 falls back to **Path B** (subprocess pool with action replay from root) and the rest of the backlog is re-scoped before 6-001 begins.

## Context

### Read (required before starting)

- `docs/decisions/009-search-time-game-model.md` — the decision this spike validates
- `docs/decisions/006-node-subprocess-lifecycle.md` — subprocess lifecycle constraints
- `docs/decisions/001-stdio-jsonl-ipc.md` — JSONL protocol the RPC must conform to
- `docs/architecture/README.md#search-time-game-model` — design summary
- `node/src/bridge/engine-bridge.js` — bridge entry point and command router
- `node/src/bridge/in-process-engine.js` — keyteki Game lifecycle
- `keyteki/server/game/game.js` — Game class internals (read-only reconnaissance)
- `keyteki/test/helpers/gameflowwrapper.js` — already-known mechanism for driving Game instances

### Write (every file that will change)

- `node/src/bridge/snapshot.js` — serialize / deserialize a `Game` instance; spike-quality OK, not production
- `node/src/bridge/engine-bridge.js` — extend command router with `snapshot` and `restore` commands
- `python/src/helperbot/infrastructure/adapters/headless_engine.py` — extend `HeadlessEngineAdapter` with `snapshot(handle) -> bytes` and `restore(blob) -> handle`
- `python/tests/integration/infrastructure/adapters/test_snapshot_restore.py` — round-trip a 30-turn game; verify restored state behaves identically
- `docs/tasks/backlog/6-000-snapshot-restore-spike.md` — Notes section: spike outcome, list of subsystems that did/did not serialize, decision (Path A or Path B fallback)
- `docs/decisions/009-search-time-game-model.md` — update Implementation checklist with spike outcome
- (Possibly) `docs/decisions/010-path-b-fallback.md` — only if spike fails and we commit to Path B

### Depends on

- 5-008 (Phase 5 sign-off) — do not start the spike on the Phase 5 branch
- ADR-009 — accepted

## Acceptance Criteria

- [ ] Given a fresh `Game` and a sequence of 30 actions, `snapshot()` produces a `bytes` blob and `restore(blob)` returns a handle whose subsequent `observe()` matches the original handle's `observe()` byte-for-byte
- [ ] Given a snapshot taken mid-turn (between sub-decisions of a single player's turn), the restored handle accepts the next legal action without error
- [ ] Given a snapshot taken before a stochastic card effect resolves, the resolved outcome on the restored handle is reproducible when the same RNG seed is supplied
- [ ] The spike either:
  - (a) Concludes with all three above criteria green within 1 week, or
  - (b) Concludes with a written failure list naming the specific keyteki subsystems that did not serialize cleanly, with at least one rejected workaround attempt per subsystem
- [ ] Decision recorded in this file's Notes section: **Path A committed** or **Path B fallback invoked** with rationale
- [ ] No production Phase 6 task (6-001 onward) starts until this task is in `completed/`

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure/adapters/test_snapshot_restore.py -v -m slow
```

Expected: if Path A is committed, all tests pass. If Path B fallback is invoked, the test file exists but is marked `@pytest.mark.skip(reason="Path B fallback per ADR-010")` and the spike outcome is documented in this task's Notes.

```bash
cd python && uv run pytest tests/integration/infrastructure/adapters/test_snapshot_restore.py::test_thirty_turn_round_trip -v -m slow --count=10
```

Expected (Path A only): 10/10 pass — round-trip stability under repeated execution.

## Notes

To be filled in by the spike. Required content on close:

- Time spent (hours / calendar days)
- Subsystems that serialized cleanly
- Subsystems that did not, with attempted workarounds
- Decision: Path A or Path B
- If Path B: link to follow-up ADR-010 documenting throughput compromises
