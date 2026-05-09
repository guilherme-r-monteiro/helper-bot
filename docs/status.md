---
updated: 2026-05-09T02:48:00Z
mode: BUILD
phase: 6
---

## Current State

**Mode:** BUILD
**Active task:** 6-002b true-blob snapshot — autonomous overnight implementation pass; **13/16 node unit tests + 4/5 python integration tests passing**; **closure barrier identified** as architectural blocker for the remaining 4 tests
**Tasks in review:** none
**Phase:** 6 of 11 — MCTS + AlphaZero
**PRD status:** Approved (REQ-021 added 2026-05-06)
**Architecture status:** Approved (but ADR-010 needs revision — see findings below)
**Branch tip:** `feat/phase-6-search-time-game-model` at `ed9d1b5` (overnight pass complete; 2 commits: `a0afacd` foundation + `ed9d1b5` generalized closure capture)

## Resume Here

Read **`docs/tasks/active/6-002b-true-blob-snapshot.md`** — it has the complete progress log, test results table, latency artifact summary, the closure barrier analysis, and recommended next-session options.

Quick summary:

1. **What works (this session's deliverables):**
   - `node/src/bridge/blob-snapshot.js` — generic DFS object-graph serializer with constructor registry, ref tracking, deterministic ordering, injection sentinels, closure rebinding for `() => this.method()` patterns. **425 lines.**
   - Mode dispatch wired through `snapshot.js`, `engine-bridge.js`, `in-process-engine.js`, and the Python adapter.
   - Round-trip equivalence at action depths {0, 1, 25, 100, 250, 500} — byte-equivalent state hash via `_summarizeState`.
   - Cross-path parity at depths {25, 100, 250} — blob-restored state matches replay-restored state at the snapshot boundary.
   - Latency budget achieved end-to-end: restore p99 < 55 ms at depth 800 (budget 100 ms), p50 ratio depth-800 vs depth-0 = 1.56× (well under the 3× O(state-size) budget). **~150× faster than action-replay at depth 800.**
   - Pre-existing test scaffolding bugs fixed: `_expandDeckCards` fallback after `Deck.prepare()` mutation, `InProcessEngine.startGame` now patches `Math.random` to match bridge behavior.

2. **What does NOT work (and why):**
   - 3 node unit tests + 1 python integration test fail with `TypeError: this.condition is not a function` or hash divergence after the first follow-up action on the blob-restored game. **Root cause: closure barrier.** Many keyteki classes store closures as instance fields (e.g. `CardEffect.condition`, `TriggeredAbility` callbacks, deferred step factories in `pipeline.pipeline[]`). These can't be JSON-serialized and can't be reconstructed via `Object.create(prototype)` because they capture non-`this` variables (typically the source Card instance) in their lexical scope.
   - ADR-010 Rationale claim that "functions live on the prototype chain... not on instance fields" is partially incorrect.

3. **Recommended next steps** (the task file has the full options matrix):
   - **Option A** (medium effort, most direct): re-instantiate cards via their card class after restore — call `card.setupAbilities()` and patch `EffectEngine.effects[]` to point at the freshly-created closures. Expected to fix the remaining 4 tests.
   - **Option E** (re-evaluate the ADR if A is too costly).

4. **Where to pick up:**
   ```bash
   cd .
   git log --oneline feat/phase-6-search-time-game-model | head -5
   # The overnight checkpoint is the most recent commit. Read its message for a one-line summary.
   cat docs/tasks/active/6-002b-true-blob-snapshot.md
   # See "Implementation Notes" section for the full progress log.
   cd node && npm test -- test/unit/bridge/blob-snapshot.test.js
   cd python && uv run pytest tests/integration/infrastructure/adapters/test_blob_snapshot_*.py -v -m slow
   ```

## Last Session

**What was done (2026-05-08 → 2026-05-09):**

- Workstation eval of 6-006c continuous loop completed earlier in the day (verification doc landed in commit `7088f4e`).
- 6-002b RED suite landed in `02c259e`.
- 2026-05-09 01:15 → 02:35 UTC: autonomous overnight implementation pass per user request ("go with no. 1 while I sleep, just make absolute sure you always keep all documentation up to date so when I wake up we can clear context and resume session"). Substantial progress: 13/16 node + 4/5 python tests passing, latency budgets achieved. Closure barrier identified as the load-bearing remaining engineering work; documented thoroughly in the task file.

**Why it stopped here:** the closure barrier requires a per-class re-instantiation strategy that's a multi-hour engineering pass on top of what's done. User decision needed in the morning on which option (A through E in the task file) to pursue.

## Blockers

- **Closure barrier on 4 of 21 tests** — full description in `docs/tasks/active/6-002b-true-blob-snapshot.md` § "The closure barrier (the architectural finding)". Recommended fix is Option A (re-instantiate cards + rebuild EffectEngine entries).
- **REQ-003 (live thecrucible.online deployment)** — Phase 9 task `9-001`. Not blocking Phase 6.

## Recent Decisions

| Decision | Rationale | Date |
|---|---|---|
| Closure barrier identified — ADR-010 Rationale needs amendment | keyteki stores closures as instance fields (CardEffect.condition, TriggeredAbility callbacks, etc.); ADR claim that "functions live on the prototype chain... not on instance fields" is partially incorrect; substantial re-instantiation work required to make blob-restored games steppable | 2026-05-09 |
| InProcessEngine.startGame now calls patchGlobalMathRandom internally | Source and replay-restored games used different RNG states (only bridge command path patched); now both consistent | 2026-05-09 |
| _expandDeckCards falls back to entry.card.id | Deck.prepare() mutates `data.cards = data.cards.map(...)` replacing top-level `id` with `{count, card, isNonDeck}`; in-process test path needs the fallback | 2026-05-09 |
| 6-002b autonomous overnight implementation | User requested continuous progress with persistent documentation for clean resume | 2026-05-09 |
| ADR-011 workers=0 retained as sequential default in TrainConfig | ~30 existing tests; workers=-1 selects auto, workers>=1 explicit | 2026-05-08 |
| copyreg.pickle global hook for MappingProxyType | spawn-mode multiprocessing pickle support | 2026-05-08 |
| torch.multiprocessing sharing_strategy = file_system | tempfile-backed shm survives worker death | 2026-05-08 |
| ADR-010: search-state snapshot strategy revisited — true blob snapshot + batched MCTS | Action-replay restore makes per-game wall time 20-30 min on RTX 3050; bulk self-play infeasible without throughput investment | 2026-05-06 |
</content>
</invoke>
