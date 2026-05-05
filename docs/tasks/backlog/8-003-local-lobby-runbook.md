---
id: 8-003
title: Local-lobby runbook + setup script
status: backlog
phase: 8
prd-ref: REQ-002
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Documented runbook (REQ-002 acceptance) that walks the developer (or a future contributor) through: bring up keyteki locally, start the bot, play a game in the browser. Includes a one-command setup script that handles the docker-compose dance.

## Context

### Read (required before starting)

- `keyteki/docs/local-development.md`
- `docs/tech-stack/keyteki.md#b-local-lobby-req-002--socketio-client-to-local-keyteki`

### Write (every file that will change)

- `docs/runbooks/local-lobby-play.md` — step-by-step instructions
- `scripts/local-lobby-up.sh` — `docker compose up` shortcut + health check + bot startup
- `scripts/local-lobby-down.sh` — clean teardown

### Depends on

- 8-002

## Acceptance Criteria

- [ ] Following the runbook from a clean machine (everything installed; keyteki not yet built) results in a playable bot in ≤ 15 minutes
- [ ] Setup script exits non-zero with a clear message if Docker is not available
- [ ] Teardown script removes containers and volumes

## Verification

```bash
bash scripts/local-lobby-up.sh && sleep 30 && bash scripts/local-lobby-down.sh
```

Expected: up succeeds (containers running, web UI reachable at `http://localhost:4000`); down cleanly removes them.

## Notes
