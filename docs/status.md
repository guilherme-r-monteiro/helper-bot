---
updated: 2026-05-05T19:45:00Z
mode: BUILD
phase: 1
---

## Current State

**Mode:** BUILD (Phase 1 in progress on `feat/phase-1-e2e-gateway`)
**Active task:** next is `docs/tasks/backlog/1-002-in-process-engine.md` — wrap keyteki Game directly (lift `gameflowwrapper.js`)
**Phase:** 1 of 11 — E2E gateway (random-vs-random end-to-end through keyteki)
**PRD status:** In Review (architecturally consumed)
**Architecture status:** In Review (7 ADRs accepted)

## Resume Here

`mv docs/tasks/backlog/1-002-in-process-engine.md docs/tasks/active/`. Read `keyteki/test/helpers/gameflowwrapper.js` and `keyteki/test/helpers/playerinteractionwrapper.js`. Then implement `node/src/bridge/in-process-engine.js` exposing `startGame`, `applyAction`, `closeGame`, plus `node/src/bridge/_card-data.js` loading from `keyteki/keyteki-json-data/packs/*.json`. Drive a real `Game` instance, observe via the engine's state-emit, and write `node/test/integration/in-process-engine.test.js` that runs at least one turn end-to-end. Note: nested submodule `keyteki/keyteki-json-data` was initialized earlier in this session (`git submodule update --init --recursive`) — pinned at `157795ad`.

## Last Session

**What was done:** Phase 0 closed and merged to `main` with `--no-ff`. Phase 1 started on `feat/phase-1-e2e-gateway`. Task 1-001 (JSONL protocol parser/emitter) implemented and reviewed: `node/src/bridge/protocol.js` + `messages.js` and `python/src/helperbot/infrastructure/adapters/_protocol.py` mirror each other; `PROTOCOL_VERSION = 1`, `BadFrameError` with 200-char truncation, 10 MB sanity bound, round-trip parametrized over all six declared message shapes (start_game, apply_action, close_game, game_started, state, error). 19 vitest + 19 pytest cases all green. Pre-commit ruff/ruff-format hooks switched to `repo: local` shell-outs (`cd python && uv run ruff …`) so per-file-ignores in `python/pyproject.toml` resolve correctly when run from repo root. Commit `68fb4ee` on `feat/phase-1-e2e-gateway`.

**Why it stopped here:** Natural per-task boundary mid-Phase-1.

## Blockers

- **REQ-003 (live thecrucible.online deployment)** — needs coordination with keyteki maintainers via Discord `#development`. Captured as Phase 9 task `9-001-coordinate-with-keyteki-maintainers.md`. Not blocking phases 1-8.

## Recent Decisions

| Decision | Rationale | Date |
|---|---|---|
| Commit + merge per phase boundary on `feat/phase-N-…` branches with `--no-ff` | User feedback (2026-05-05): keep phase boundaries visible in git history; avoid accumulating dirty state into the next phase | 2026-05-05 |
| Pre-commit's mypy hook delegates to local `uv run mypy` (cd python && ...) | mypy resolves layer-relative paths from `python/pyproject.toml`; running from repo root would not | 2026-05-05 |
| `default_language_version: node: system` in `.pre-commit-config.yaml` | nodeenv prebuilt `v22` archive is not resolvable here; system node 20.x is sufficient for prettier/eslint hooks | 2026-05-05 |
| Coverage scope = `helperbot.domain` + `helperbot.application` (not full package) | REQ-018 floor applies to layers we control; infrastructure adapters cross to PyTorch/Node and are exercised via integration tests instead | 2026-05-05 |
| import-linter `unmatched_ignore_imports_alerting = "none"` for the torch-exception contract | Contract dormant until torch is imported; activates automatically once Phase 5/6 lands `train_policy.py` and `neural_policy.py` | 2026-05-05 |
