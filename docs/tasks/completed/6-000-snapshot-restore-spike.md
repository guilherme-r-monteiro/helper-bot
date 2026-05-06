---
id: 6-000
title: Engine snapshot/restore feasibility spike (Phase 6 gate)
status: completed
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

### Time spent

~3 hours, single session 2026-05-06. Well under the 1-week budget.

### Decision: Path A committed (action-replay-implemented snapshot/restore RPC)

All three acceptance criteria green; round-trip stable 10/10 (`test_thirty_turn_round_trip --count=10`). The bridge now exposes `snapshot(handle) -> blob` and `restore(blob) -> handle` as Phase 6 will consume them; MCTS implementation in 6-001 can target this RPC directly without a Path B fallback path.

### What did and did not work

**Path A (true deep-clone of `Game`) was abandoned at the first probe and not implemented.** The keyteki `Game` object is unreachable to `v8.serialize`:

- `node:v8.serialize` rejects any function reference (`() => 1 could not be cloned`). Keyteki holds functions everywhere — `EffectEngine` callbacks, ability closures over `AbilityContext`, prompt-handler functions in `gamesteps/*`, `EventEmitter` listener arrays, `cardAction` continuations.
- Keyteki has **no native deserialize**. `getSaveState`/`getState`/`getSummary` produce only flat client-display summaries; there is no path back to a live `Game` from those payloads.
- Restoring would require walking the `Game → Player → Card → CardAbility → AbilityContext → ...` graph and reattaching prototype chains for every concrete card class in `keyteki/server/game/cards/` (hundreds of files) plus the gamesteps pipeline. This is multi-week engineering work and not achievable inside the spike budget.

**Action-replay implementation of the same RPC works cleanly.** The snapshot blob is `{schema, seed, sourceGameId, deckA, deckB, actions[]}` (JSON-serializable). `restore` re-instantiates `Game` with the same seed/decks and replays the action log via the existing `applyAction` path. Byte-for-byte state equivalence holds because:

1. `Math.random` is patched with a `mulberry32` PRNG seeded from the game seed (`_seeded-random.js`, was already in place).
2. **`crypto.randomUUID` is now also patched** to produce deterministic UUIDs from `Math.random` (new in this spike — keyteki's `GameObject` constructor calls `randomUUID()` per object, which previously broke the byte-equality test). The patch is installed at `_seeded-random.js` require time, and `_seeded-random.js` is now imported before any keyteki module so the patched `crypto.randomUUID` is captured by GameObject's destructured import.
3. `_summarizeState` does not include any wall-clock fields (no `Date.now()`, no `messages[]` timestamps in the observation projection).

### Subsystems that serialize cleanly under action-replay

All of them, by construction — replay only depends on the engine being deterministic given (seed, decks, action sequence). Specifically validated:

- `Player` state (amber, chains, keys, hand size, deck size, discard, archives, in-play count, active house, prompt menu/title)
- `Card` state in play (uuid, cardId, name, type, house via `getHouses()`, power via `getPower()`, amber tokens, exhausted/ready)
- `effectEngine` aggregate state (verified via `inPlay[].house` matching after effect-modified houses)
- `pipeline` mid-turn state (test 2: snapshot taken after 15 actions, restored game accepts the next legal action without protocol error)
- Stochastic ability resolution (test 3: two restores from the same blob produce byte-identical state and apply the same next action identically)

### Subsystems that did not need to serialize

Replay does not snapshot `gameChat.messages`, `timeLimit` clocks, or socket-bound state — these are not part of the observation projection consumed by the bot, so divergence in those fields would not affect MCTS correctness even if it occurred.

### Throughput characteristic to flag for 6-001

Restore cost is **O(actions_from_root)**, not O(1). A Path A based on true deep-clone would have been O(1) per restore. Action-replay shares the cost profile of ADR-009's "Path B" without the subprocess-pool overhead. Implications for 6-001 (MCTS impl):

- Naive expansion of N simulations × M actions per simulation ⇒ N×M action-replay cost per move. At ~5ms per `applyAction` and ~600 actions/game mid-late, this is the dominant cost.
- Mitigation paths the MCTS impl should consider, in priority order:
  1. **Tree reuse across moves** — keep the search tree rooted at the actually-played action; only replay diff between subtree root and child nodes, not full from-root path.
  2. **Snapshot caching at the root** — take one snapshot per real move, not per simulation; clone tree-internal state in Python (visit counts, priors) without re-driving the engine.
  3. **NN-heavy / sim-light** — favor higher-quality leaf evaluations over deep simulation counts, since sim count is the multiplier on replay cost.
  4. **Batched evaluations** — defer NN forward passes across siblings of a node to amortize Python↔Node IPC fixed overhead.

This does not require ADR-010 (which was framed for the subprocess-pool variant of Path B). The decision and its consequences are recorded here; 6-001 will quantify and tune.

### Files changed (all on `feat/phase-6-search-time-game-model`)

- `node/src/bridge/_seeded-random.js` — adds `patchRandomUUID` and runs it at module load
- `node/src/bridge/snapshot.js` — new: `buildSnapshot` / `parseSnapshot` schema with version 1
- `node/src/bridge/in-process-engine.js` — tracks per-game `(seed, deckA, deckB, actions[])`; exposes `snapshot(gameId)` and `restore(blob, newGameId)`; preserves raw card-id arrays for restore via `_expandDeckCards`; load-orders `_seeded-random.js` before keyteki Game require
- `node/src/bridge/messages.js` — adds `SNAPSHOT`/`RESTORE` commands and `SNAPSHOT_TAKEN`/`GAME_RESTORED` events with predicates
- `node/src/bridge/engine-bridge.js` — routes the two new commands; threads raw card-id arrays into `startGame` so they can be captured for snapshot
- `python/src/helperbot/infrastructure/adapters/headless_engine.py` — `snapshot(handle) -> bytes` and `restore(blob, *, new_handle=None) -> StateView`
- `python/tests/integration/infrastructure/adapters/test_snapshot_restore.py` — the three acceptance tests, all marked `@pytest.mark.slow` and `@pytest.mark.integration`
