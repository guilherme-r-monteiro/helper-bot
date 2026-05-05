---
id: 1-005
title: Python IGameEngine port + HeadlessEngineAdapter
status: backlog
phase: 1
prd-ref: REQ-001, REQ-015
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Define the `IGameEngine` port in the application layer and ship its first concrete adapter: `HeadlessEngineAdapter`, which spawns and manages a Node `engine-bridge.js` subprocess. This is the *Python-side* counterpart to Phase 1's Node work — it's how Python use cases will drive games.

## Context

### Read (required before starting)

- `docs/architecture/README.md#layer-definitions` — port placement
- `docs/decisions/001-stdio-jsonl-ipc.md`
- `python/src/helperbot/infrastructure/adapters/_protocol.py` (from 1-001)
- `node/src/bridge/engine-bridge.js` (from 1-003) — to know the entry point

### Write (every file that will change)

- `python/src/helperbot/application/ports/game_engine.py` — `IGameEngine` Protocol with `start_game`, `observe`, `apply_action`, `close`; type-only definitions of `GameHandle`, `StateView`, `Outcome`, `LegalActions`
- `python/src/helperbot/infrastructure/adapters/headless_engine.py` — `HeadlessEngineAdapter(IGameEngine)`: spawns Node subprocess via `subprocess.Popen` with `text=True, encoding="utf-8"`, manages a write/read mutex, handles graceful shutdown via `__enter__`/`__exit__` and `close()`. Catches `BadFrameError`, surfaces engine `error` events as `GameAbortedError` from the domain.
- `python/src/helperbot/infrastructure/adapters/_subprocess.py` — small helper for line-buffered subprocess IO with line-emit events
- `python/tests/unit/application/test_game_engine_port.py` — verify the Protocol shape is structurally typed (mypy + a runtime `isinstance` check via `typing.runtime_checkable`)

### Depends on

- 1-001 (protocol module on Python side)
- 1-003 (engine-bridge entry point Python will spawn)

## Acceptance Criteria

- [ ] `IGameEngine` is a `@runtime_checkable Protocol` in the application layer
- [ ] `HeadlessEngineAdapter` is in the infrastructure layer; importing it from a domain or application file fails the import-linter check
- [ ] Adapter constructor accepts a `node_executable_path` and `bridge_script_path` — no hardcoded paths
- [ ] Adapter as context manager: `with HeadlessEngineAdapter(...) as engine:` ensures the subprocess is killed on exit even if an exception propagates
- [ ] `close()` is idempotent — calling twice does not raise
- [ ] If the subprocess emits an `error` event, the adapter raises `GameAbortedError` with the engine's error code as the message

## Verification

```bash
cd python && uv run pytest tests/unit/application/test_game_engine_port.py -v && uv run lint-imports
```

Expected: tests pass; import-linter exit 0.

## Notes
