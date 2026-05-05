---
id: 9-002
title: live-bridge.js — thecrucible.online client
status: backlog
phase: 9
prd-ref: REQ-003
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Node bridge for the live integration. Identical to `local-lobby-bridge.js` modulo URL + credentials handling; respects the rate/hour constraints recorded in ADR-009 (from 9-001).

## Context

### Read (required before starting)

- `node/src/bridge/local-lobby-bridge.js` (from 8-001)
- `docs/decisions/009-live-deployment-policy.md` (from 9-001)

### Write (every file that will change)

- `node/src/bridge/live-bridge.js` — entry point with `--url wss://thecrucible.online/...` and credentials from a file (never CLI args, never env-baked); rate limiter; hours guard
- `node/test/integration/live-bridge.test.js` — tagged `requires-live-credentials`; opt-in only, runs only when env var `HELPERBOT_LIVE_TEST=1` is set

### Depends on

- 8-001, 9-001

## Acceptance Criteria

- [ ] Credentials never appear in any logged output (CI scrubs check)
- [ ] Rate limiter enforces the agreed ceiling (e.g. one game at a time; configurable cooldown between games)
- [ ] Hours guard blocks connection attempts outside agreed hours (if applicable)

## Verification

```bash
cd node && grep -r 'process.env.PASSWORD\|process.env.TOKEN' src/bridge/live-bridge.js | wc -l
```

Expected: 0 matches (credentials must come from a file, not env). Then run integration test if credentials are configured.

## Notes
