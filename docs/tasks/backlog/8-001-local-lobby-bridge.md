---
id: 8-001
title: local-lobby-bridge.js — socket.io client to local keyteki
status: backlog
phase: 8
prd-ref: REQ-002
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Node bridge that connects to a locally-running keyteki instance via socket.io and translates keyteki's lobby/game protocol to/from our JSONL frame format. Same JSONL surface as `engine-bridge.js` so the Python adapter is identical above the bridge.

## Context

### Read (required before starting)

- `keyteki/server/lobby.js` — socket events: `authenticate`, lobby/game lifecycle
- `keyteki/server/socket.js` — auth wrapping
- `node/src/bridge/engine-bridge.js` (from 1-003) — pattern we're matching
- `docs/tech-stack/keyteki.md#b-local-lobby-req-002--socketio-client-to-local-keyteki`

### Write (every file that will change)

- `node/src/bridge/local-lobby-bridge.js` — entry point with `--url ws://localhost:4000` and `--username` / `--password` flags; authenticates as a bot user; joins/creates a lobby; forwards game state via JSONL
- `node/test/integration/local-lobby-bridge.test.js` — spins up a docker-composed keyteki (skipped on CI; tagged `requires-keyteki`); runs the bridge; asserts authentication + game start

### Depends on

- 1-003

## Acceptance Criteria

- [ ] Bridge can authenticate against a local keyteki using test credentials (`test0` / `password`)
- [ ] Bridge translates incoming socket events to JSONL events with the same shape as engine-bridge events
- [ ] On socket disconnect, bridge attempts bounded reconnects (configurable; default 3) before giving up

## Verification

```bash
cd node && npx vitest run test/integration/local-lobby-bridge.test.js -t "requires-keyteki"
```

Expected: when keyteki is running locally, test passes; otherwise test is skipped with a clear message.

## Notes
