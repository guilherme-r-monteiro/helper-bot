---
id: 8-004
title: HUMAN CHECKPOINT — Play a game against the bot in a browser
status: backlog
phase: 8
prd-ref: REQ-002, REQ-017
created: 2026-05-05
updated: 2026-05-05
---

## Objective

End-of-Phase-8 human-validation checkpoint. Developer follows the runbook, brings up local keyteki, starts the bot, opens a browser, plays a complete KeyForge game against HelperBot, and signs off.

## Context

### Read (required before starting)

- `docs/runbooks/local-lobby-play.md` (from 8-003)

### Write (every file that will change)

- `docs/tasks/completed/8-004-CHECKPOINT-play-game-in-browser.md` — append `## Sign-off` with the developer's first impression of the bot's strength
- `docs/status.md` — phase to 9

### Depends on

- 8-001, 8-002, 8-003

## Acceptance Criteria

- [ ] Developer plays a complete game (one player forges three keys, or one player concedes)
- [ ] Bot does not produce a visible error in the browser UI during play
- [ ] Developer notes their impression of the bot's strength (subjective; informs whether more training is needed before Phase 9)
- [ ] Developer signs off in this file's `## Sign-off` section

## Verification

Manual — there is no automated check for "a human played a complete game in a browser."

## Notes

**Human checkpoint.** This is the most user-facing milestone before live deployment. Take the bot's UI behavior seriously here; live deployment to public users (Phase 9) will surface any remaining UI surface issues.
