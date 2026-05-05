---
id: 8-002
title: LocalLobbyEngineAdapter (Python)
status: backlog
phase: 8
prd-ref: REQ-002
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Python adapter that wraps `local-lobby-bridge.js` — same shape as `HeadlessEngineAdapter`, different bridge script and constructor parameters. Implements `IGameEngine`.

## Context

### Read (required before starting)

- `python/src/helperbot/infrastructure/adapters/headless_engine.py` (from 1-005)
- `node/src/bridge/local-lobby-bridge.js` (from 8-001)

### Write (every file that will change)

- `python/src/helperbot/infrastructure/adapters/local_lobby_engine.py` — `LocalLobbyEngineAdapter(IGameEngine)`; constructor: `bridge_script`, `keyteki_url`, `credentials`
- `python/src/helperbot/infrastructure/cli/play_local_lobby_cmd.py` — `helperbot play local-lobby --bot <id> --deck <id>`
- `python/tests/integration/infrastructure/test_local_lobby_adapter.py` — tagged `requires-keyteki`; spawns bridge against a local keyteki; plays one game

### Depends on

- 8-001, 1-005

## Acceptance Criteria

- [ ] Adapter shape matches `HeadlessEngineAdapter` (Liskov-subtitutable as `IGameEngine`)
- [ ] CLI mode supports `--bot heuristic`, `--bot random`, `--bot bundle:<path>`
- [ ] Disconnection handling: on bounded-reconnect failure, raises `GameAbortedError`

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure/test_local_lobby_adapter.py -v -m requires_keyteki
```

Expected: passes when a local keyteki is running.

## Notes
