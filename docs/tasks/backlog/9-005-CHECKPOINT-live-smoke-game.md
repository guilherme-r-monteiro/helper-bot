---
id: 9-005
title: HUMAN CHECKPOINT — Live smoke game against a real user
status: backlog
phase: 9
prd-ref: REQ-003, REQ-017
created: 2026-05-05
updated: 2026-05-05
---

## Objective

End-of-Phase-9 human-validation checkpoint. Developer (or a coordinated friend) plays one live game against HelperBot on thecrucible.online. Bot completes the game cleanly. No protocol errors, no rate-limit violations, no credential leaks.

## Context

### Read (required before starting)

- `docs/runbooks/live-play.md` (from 9-004)
- `docs/decisions/009-live-deployment-policy.md`

### Write (every file that will change)

- `docs/tasks/completed/9-005-CHECKPOINT-live-smoke-game.md` — append `## Sign-off` with game outcome, any incidents, opponent's reaction (if available)
- `docs/status.md` — phase to 10

### Depends on

- 9-001 .. 9-004
- 7-006 (must have a working ONNX bundle to deploy)

## Acceptance Criteria

- [ ] One live game completes from authentication through forge-three-keys (or concession)
- [ ] No `bot-internal-error` outcome
- [ ] Rate-limit was respected (verified in logs)
- [ ] No credential string appears in any committed log file
- [ ] Developer signs off in this file's `## Sign-off` section

## Verification

Manual. The artifact is the live game itself. Logs from the run go in `runs/<live-run-id>/`.

## Notes

**Human checkpoint.** This is the most consequential moment of the project — real users seeing real behavior. If anything goes wrong, postmortem first, then refine.
