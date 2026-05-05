---
id: 3-005
title: HUMAN CHECKPOINT — Replay system eyeballed
status: backlog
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

- [ ] Developer plays a random-vs-random game (re-run a Phase 1 test) and locates the replay file
- [ ] Developer runs `helperbot replay <game-id>` and steps through interactively
- [ ] Developer confirms each step shows enough information to reason about the game (legal moves, state changes, current player)
- [ ] If gaps are found, developer files refinement tasks in `docs/tasks/backlog/3-NNN-refine-*.md` before signing off

## Verification

```bash
cd python && uv run helperbot replay $(ls -1 replays/ | head -1 | sed 's/.jsonl//') --no-interactive | head -50
```

Expected: rich textual replay output. Developer signs off.

## Notes

**This is a human checkpoint.**
