---
id: 1-001
title: JSONL bridge protocol spec + parser/emitter
status: backlog
phase: 1
prd-ref: REQ-001
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Define and implement the JSONL framing layer Python uses to talk to the Node engine bridge (per ADR-001). This is the protocol contract that subsequent tasks (1-002 through 1-007) build on; getting it wrong cascades.

## Context

### Read (required before starting)

- `docs/decisions/001-stdio-jsonl-ipc.md` — frame format, version field
- `docs/architecture/README.md#data-flow` — command/event vocabulary
- `docs/tech-stack/keyteki.md#three-integration-modes` — what the Node side is wrapping

### Write (every file that will change)

- `node/src/bridge/protocol.js` — `parseFrame(line) -> object`, `emitFrame(obj) -> string`, `PROTOCOL_VERSION = 1`; throws `BadFrameError` on malformed JSON; rejects frames missing `protocol_version` or with mismatched version
- `node/src/bridge/messages.js` — TypeScript-style JSDoc declarations for every command (`start_game`, `apply_action`, `close_game`) and event (`game_started`, `state`, `error`)
- `node/test/unit/protocol.test.js` — vitest unit tests covering: round-trip a frame; reject non-JSON; reject missing version; reject mismatched version
- `python/src/helperbot/infrastructure/adapters/_protocol.py` — Python mirror: `parse_frame(line) -> dict`, `emit_frame(obj) -> str`, version constant; matching exceptions
- `python/tests/unit/infrastructure/test_protocol.py` — pytest mirror of the vitest cases plus a parametrized cross-roundtrip test using fixed JSON lines

### Depends on

- 0-008 (Phase 0 checkpoint)

## Acceptance Criteria

- [ ] `PROTOCOL_VERSION = 1` declared in both Node and Python and is the single literal each side imports
- [ ] Given a malformed JSON line, both sides raise `BadFrameError` (or its language-equivalent class name) with a message that includes the offending line truncated to 200 chars
- [ ] Given a frame with `protocol_version: 999`, both sides reject with a clear version-mismatch error
- [ ] Round-trip property: `parse_frame(emit_frame(x)) == x` for every shape declared in `messages.js`
- [ ] No frame larger than 10 MB is emitted (sanity bound; oversized frames raise)

## Verification

```bash
cd node && npx vitest run test/unit/protocol.test.js
```

Expected: all tests pass.

```bash
cd python && uv run pytest tests/unit/infrastructure/test_protocol.py -v
```

Expected: all tests pass.

## Notes
