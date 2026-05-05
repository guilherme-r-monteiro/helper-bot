---
id: 9-004
title: Live deployment runbook
status: backlog
phase: 9
prd-ref: REQ-003
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Document the live-deployment runbook: credentials provisioning, starting the bot, monitoring (which logs to watch), kill switch, post-incident recovery. This is what the developer follows when actually running HelperBot live.

## Context

### Read (required before starting)

- `docs/decisions/009-live-deployment-policy.md`
- `docs/runbooks/local-lobby-play.md` (from 8-003)

### Write (every file that will change)

- `docs/runbooks/live-play.md` — preflight checks, start command, monitoring, kill switch, abort on disconnect, postmortem template
- `scripts/live-up.sh` — start with safety checks
- `scripts/live-kill.sh` — graceful shutdown that completes the current game (or surrenders) before exiting

### Depends on

- 9-003

## Acceptance Criteria

- [ ] Preflight checks include: credentials file permissions, ADR-009 hours guard, rate limit configured, monitoring open
- [ ] Kill switch results in either a completed game or a clean concession; never a mid-game disconnect
- [ ] Runbook includes a "what to do if the bot misbehaves in front of a real user" section

## Verification

```bash
bash -n scripts/live-up.sh && bash -n scripts/live-kill.sh
```

Expected: scripts have valid bash syntax. Manual review of runbook content by developer.

## Notes
