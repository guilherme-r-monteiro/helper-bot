---
id: 9-003
title: LiveEngineAdapter (Python) + credentials handling
status: backlog
phase: 9
prd-ref: REQ-003
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Python adapter wrapping `live-bridge.js`. Separate from `LocalLobbyEngineAdapter` only because the constructor signature reflects production-grade credentials handling: no env vars, no command-line passing, only a credentials file path with strict file permissions check.

## Context

### Read (required before starting)

- `python/src/helperbot/infrastructure/adapters/local_lobby_engine.py` (from 8-002)
- `docs/decisions/009-live-deployment-policy.md`

### Write (every file that will change)

- `python/src/helperbot/infrastructure/adapters/live_engine.py` — `LiveEngineAdapter(IGameEngine)`; refuses to start if credentials file is world-readable
- `python/src/helperbot/infrastructure/cli/play_live_cmd.py` — `helperbot play live --bot <id> --deck <id> --credentials <path>`
- `python/tests/integration/infrastructure/test_live_adapter.py` — tagged `requires-live-credentials`

### Depends on

- 9-002, 8-002

## Acceptance Criteria

- [ ] Adapter raises `InsecureCredentialsError` if `stat(credentials_path).st_mode` shows world or group readable bits set
- [ ] Adapter does not log credentials at any log level
- [ ] `helperbot play live` requires the explicit `--credentials` arg; no default lookup

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure/test_live_adapter.py::test_credentials_file_permissions -v
```

Expected: file-permissions check test passes regardless of whether live credentials are configured.

## Notes
