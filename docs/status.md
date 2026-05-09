---
updated: 2026-05-09T21:10:00Z
mode: BUILD
phase: 6
---

## Current State

**Mode:** BUILD
**Active task:** none — 6-009b just landed in review (10 Node unit + 7 Python unit + 3 slow integration tests, all green)
**Tasks in review:** 6-009b (this session); 6-006 (older, unchanged)
**Phase:** 6 of 11 — MCTS + AlphaZero
**PRD status:** Approved (REQ-021 added 2026-05-06)
**Architecture status:** Approved (ADR-010 reflects path B closure-barrier limitation)
**Branch tip:** `feat/phase-6-search-time-game-model` at `84a3235` (6-009a); 6-009b uncommitted on top.

## Resume Here

Two viable next tracks:

**Track A — gpu-host soak (`6-007`).** Long-running training task gating REQ-014.
Belongs on gpu-host (RTX 4000 Ada via `ssh gpu-host`); see global memory
`gpu-host-wireguard.md` and `project_training_target.md`. Read
`docs/tasks/backlog/6-007-1hour-stability-run.md`.

**Track B — local play-time MCTS (`6-009c`).** With 6-009b's scrubber landed, the
next sub-task is `PlayTimeMctsPolicy` + non-cheating runtime audit. Read
`docs/tasks/backlog/6-009c-playtime-mcts-policy.md`.

The pieces 6-009b shipped that 6-009c will consume:
- Python: `extract_observed_facts(blob_dict)` and `constraints_from_observed_facts(facts, perspective_player_index=...)` in `helperbot.infrastructure.policies._determinization_bridge`.
- Python: `HeadlessEngineAdapter.scrub_snapshot(blob, det_wire)` end-to-end (~25 ms p99 incl. IPC).
- Python: `determinization_to_wire(det)` to convert sampler output to the IPC payload.
- Node: `scrubBlob(blob, det)` performs a pure-permutation install of a sampled hand+deck (≈1 ms p99).

**Verify state with these commands:**

```bash
cd node && npm test
# Expected: 74/74

cd python && uv run pytest tests/unit -q --no-cov
# Expected: 446/446

cd python && uv run pytest tests/integration/infrastructure/adapters/test_blob_snapshot_*.py tests/integration/infrastructure/adapters/test_blob_scrub.py -m slow --no-cov
# Expected: 8/8

cd python && uv run lint-imports
# Expected: 2/2 contracts kept
```

## What's Left for Phase 6

- **6-006b** Periodic checkpoint + resume — prerequisite for any training session
  longer than ~1 hour on gpu-host; lets the box be freed periodically without
  losing replay buffer / optimizer state. Local-machine work; ~1 session.
- **6-007** 1-hour stability training run on gpu-host (REQ-014 gating). Does NOT
  strictly require 6-006b (1 hour is short enough to run in one sitting), but the
  multi-day training that follows 6-008 does.
- **6-008** CHECKPOINT-alphazero-stable — verifies the 6-007 run cleared its bars.
- **6-009** ↳ split into:
  - **6-009a** ✅ determinization sampler.
  - **6-009b** ✅ blob determinization scrubber (this session — in review).
  - **6-009c** PlayTimeMctsPolicy + non-cheating runtime audit.
  - **6-009d** 50-game strength test on gpu-host (closes original 6-009 acceptance).

## Last Session Summary

**What was done (2026-05-09 ~19:00 → 20:30 UTC, 6-009b slice):**

- Implemented `node/src/bridge/blob-determinization.js` exporting `extractObservedFacts(blob)` and `scrubBlob(blob, determinization)`. The scrubber installs a sampled hidden state by permuting existing Card-Instance refs across each player's hand+deck slots, mutating only `card.location`. No re-classing or ability rebuild — the multiset of card-ids in the hidden pool is invariant under determinization, so a permutation is sufficient.
- Wired `scrub_snapshot` IPC frame into `node/src/bridge/messages.js` (new command/event constants) and `engine-bridge.js` (`handleScrubSnapshot`).
- Added Python adapter method `HeadlessEngineAdapter.scrub_snapshot(blob, det_wire)` that round-trips the IPC frame.
- Added Python helper module `_determinization_bridge.py`:
  - `extract_observed_facts(blob_dict)` — pure-Python blob walker mirroring the Node version (avoids extra IPC round-trips during MCTS).
  - `constraints_from_observed_facts(facts, perspective_player_index=...)` — projects facts into `PlayerConstraints` based on perspective (own zones known, opponent's hand/deck unknown).
  - `determinization_to_wire(det)` — converts sampler output to the IPC payload.
- Tests:
  - Node unit: 10/10 (`blob-determinization.test.js`) — module shape, observed-facts shape, identity scrub, permuted scrub, multiset rejection, size-mismatch rejection, no-input-mutation, 25-action no-throw post-restore, latency p99 < 30 ms.
  - Python unit: 7/7 (`test_determinization_bridge.py`) — perspective-based constraint construction, wire shape, sampler round-trip.
  - Python slow integration: 3/3 (`test_blob_scrub.py`) — identity scrub preserves visible state, sampled scrub round-trip survives 25 actions, scrub_snapshot p99 < 100 ms (actual ~25 ms).

**Test counts at session close:**
- Node: 74/74 (was 64).
- Python unit: 446/446 (was 439).
- Python slow blob integration set: 8/8 (was 5; +3 scrub).
- Import-linter contracts: 2/2 kept.

**Why it stopped here:** 6-009b is in review; logical next is to commit and either start 6-009c (PlayTimeMctsPolicy) or kick off the 6-007 gpu-host soak.

## Blockers

- **6-007 must run on gpu-host** (RTX 4000 Ada, 32 cores, 62 GB) — local RTX 3050 is
  not the training target. Sync the branch over vpn0 and run there.
- **6-009c will need to finalize the perspective contract** — 6-009b's scrubber accepts a
  full `DeterminizedState` with hand+deck for both players. The MCTS policy must decide
  whether to also resample the bot's own deck order (recommended: yes, treat draws as
  random) and how to enforce non-cheating projection at runtime.

## Recent Decisions

| Decision | Rationale | Date |
|---|---|---|
| ADR-012: pure-permutation scrubber (no re-class, no ability rebuild) | Card-id multiset in opponent's hidden zones is invariant for a given snapshot — only positions are unknown. Permutation matches the determinization at < 1 ms p99 and dodges the closure-barrier hazard from 6-002b entirely. | 2026-05-09 |
| Python-side `extract_observed_facts` mirrors Node `extractObservedFacts` | MCTS rollouts hammer this on every expansion. Local Python walk over the JSON blob avoids one IPC round-trip per node. Both implementations share the same wire shape so they stay in sync via the unit tests. | 2026-05-09 |
| Path B for closure barrier (drop active prompt + re-derive) | User-confirmed; simpler than path A's monkey-patch + re-queue. Mid-prompt restore loses the prompt; parent step re-prompts. Steady-state correctness preserved, which is the dominant case for MCTS rollouts. | 2026-05-09 |
| Default `snapshot_mode` = `blob` after path B lands | All gate tests green; blob path is now the production path. Replay path remains accessible via `mode='replay'` for cross-process bootstrap and as a correctness oracle in tests. | 2026-05-09 |
| Parity test re-spec'd to match path B guarantees | Original 200-action exact-parity assertion was incompatible with path B by design. New assertion: immediate hash equality + 15-action best-effort parity window + 50-action no-throw budget. | 2026-05-09 |
| ADR-010: search-state snapshot strategy — true blob snapshot + batched MCTS | Action-replay restore makes per-game wall time 20-30 min on RTX 3050; bulk self-play infeasible without throughput investment. | 2026-05-06 |
