---
id: 1-003
title: engine-bridge.js — stdio JSONL entry point wrapping in-process engine
status: backlog
phase: 1
prd-ref: REQ-001
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Build the Node executable that Python spawns: reads JSONL commands from stdin, invokes `InProcessEngine`, writes JSONL events to stdout. This is the wire-level realization of REQ-001's "headless engine binding" — it's what `HeadlessEngineAdapter` (1-005) talks to.

## Context

### Read (required before starting)

- `docs/decisions/001-stdio-jsonl-ipc.md`
- `node/src/bridge/protocol.js` (from 1-001)
- `node/src/bridge/in-process-engine.js` (from 1-002)

### Write (every file that will change)

- `node/src/bridge/engine-bridge.js` — Node entry point (shebang `#!/usr/bin/env node`); reads stdin line-by-line, dispatches `start_game | apply_action | close_game`, writes events. On any unhandled exception emits `{event: "error", ...}` and exits with non-zero code. Logs go to stderr only.
- `node/package.json` — add `"bin": { "helperbot-engine-bridge": "src/bridge/engine-bridge.js" }`
- `node/test/integration/engine-bridge.test.js` — vitest spec that spawns the bridge as a child process, writes a `start_game` frame, reads back `game_started`, then sends `close_game`, asserts subprocess exits cleanly

### Depends on

- 1-001
- 1-002

## Acceptance Criteria

- [ ] Sending a `start_game` frame produces a single `game_started` event with a `game_id`
- [ ] Sending `apply_action` for an illegal action produces an `error` event whose `code` is `"illegal-action"` (not a subprocess crash)
- [ ] Sending `close_game` causes the bridge to log to stderr and continue accepting new commands
- [ ] Sending EOF on stdin causes the bridge to exit with code 0
- [ ] No uncaught exception ever causes a non-error exit code; either the bridge handles it (emit error event, continue) or it emits an error event then exits non-zero deliberately

## Verification

```bash
cd node && npx vitest run test/integration/engine-bridge.test.js
```

Expected: integration test passes; subprocess shutdown is clean (no orphan).

## Notes
