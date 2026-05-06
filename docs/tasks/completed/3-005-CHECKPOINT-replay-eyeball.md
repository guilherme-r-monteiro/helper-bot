---
id: 3-005
title: HUMAN CHECKPOINT — Replay system eyeballed
status: completed
phase: 3
prd-ref: REQ-011, REQ-017
created: 2026-05-05
updated: 2026-05-05
---

## Objective

End-of-Phase-3 human-validation checkpoint. Developer steps through a recorded random-vs-random game using the replay viewer and confirms the visualization is genuinely useful for debugging — not just technically correct.

## Context

### Read (required before starting)

- All Phase 3 task files in `docs/tasks/completed/3-*.md`

### Write (every file that will change)

- `docs/tasks/completed/3-005-CHECKPOINT-replay-eyeball.md` — append `## Sign-off`
- `docs/status.md` — phase to 4

### Depends on

- 3-001 .. 3-004

## Acceptance Criteria

- [x] Developer plays a random-vs-random game (re-run a Phase 1 test) and locates the replay file
- [x] Developer runs `helperbot replay <game-id>` and steps through interactively
- [x] Developer confirms each step shows enough information to reason about the game (legal moves, state changes, current player)
- [x] If gaps are found, developer files refinement tasks in `docs/tasks/backlog/3-NNN-refine-*.md` before signing off

## Verification

```bash
cd python && uv run helperbot replay $(ls -1 replays/ | head -1 | sed 's/.jsonl//') --no-interactive | head -50
```

Expected: rich textual replay output. Developer signs off.

## Notes

**This is a human checkpoint.**

## Sign-off

**Signed off:** 2026-05-05 by user (guilhermeromonteiro@gmail.com)

- Recorded a random-vs-random game with `HeadlessEngineAdapter(replay_store=JsonlReplayStore(...))`. Resulting file: `replays/0cd64ee0b3ac4ca1bba1a8609ec51dee.jsonl` (1.2 MB, 1,358 steps, terminal `Terminal(winner='player1', reason='keys')`).
- `helperbot replay <game-id> --no-interactive` and the interactive (n/p/q) loop both work end-to-end. Each step renders state hash prefix, action wire form (with `cardName`, `house`, `cardType`, `location`, `player`), and reward.
- **Engine-correctness audit:** cross-referenced the 869 `click_card` actions against `players[*].activeHouse` in the engine state and against per-step `state_hash`:
  - 148 hand-plays where card `house` matched the active house — all 148 changed state (legal plays).
  - 536 hand-plays where card `house` did NOT match — **all 536 were no-ops** (state hash unchanged before/after). The keyteki engine silently rejected every off-house hand click.
  - 488 menu_button actions all changed state.
  - Confirms: engine never accepts an illegal move; the recorded actions reflect bot *clicks*, not engine state changes.
- **Known viewer limitation (not blocking):** ~80% of `click_card` actions in a random-vs-random game are no-ops because the bridge's `legal_actions` returns every clickable card target, not just legal moves. This is the same observation-richness gap already tracked in `docs/tasks/backlog/4-006-enrich-observation-for-heuristic.md` and resolved as part of Phase 4. No additional refinement task filed; the user explicitly opted not to add a no-op marker to the viewer.

Phase 3 closed.
