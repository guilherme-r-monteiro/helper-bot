---
updated: 2026-05-05T20:30:00Z
mode: BUILD
phase: 1
---

## Current State

**Mode:** BUILD (Phase 1 in progress on `feat/phase-1-e2e-gateway`)
**Active task:** 1-002 in REVIEW (background agent verifying); next is `docs/tasks/backlog/1-003-engine-bridge-stdio.md` — wrap InProcessEngine in stdio JSONL bridge
**Phase:** 1 of 11 — E2E gateway (random-vs-random end-to-end through keyteki)
**PRD status:** In Review (architecturally consumed)
**Architecture status:** In Review (7 ADRs accepted)

## Resume Here

Wait for REVIEW agent on 1-002 (background ID `a73ca2adecf30d8ed`). Once it reports PASS, address the next task: `mv docs/tasks/backlog/1-003-engine-bridge-stdio.md docs/tasks/active/`. Read `node/src/bridge/protocol.js` + `messages.js` + `in-process-engine.js` + the task file, then implement `node/src/bridge/engine-bridge.js` as a stdio JSONL loop that wraps InProcessEngine: parse start_game / apply_action / close_game frames in, emit game_started / state / error frames out. Add `node/test/integration/engine-bridge.test.js` driving it via spawned child_process.

## Last Session

**What was done:** Task 1-002 (in-process engine) implemented and tested. `node/src/bridge/_card-data.js` loads `keyteki/keyteki-json-data/packs/*.json` deterministically (sorted by file name, redemption-house dedupe matches keyteki convention) and exposes `buildMinimalDeck(houses, name)` returning a 36-card 3-house deck shape that `Player.selectDeck` accepts. `node/src/bridge/in-process-engine.js` constructs a real `Game` instance (router stubs throw on engine errors), drives via `cardClicked` and `menuButton`, observes via `player.promptState`, returns compact summarized state plus enumerated `legal_actions` (menu_button + click_card kinds, each tagged with player). 10 vitest cases under `node/test/integration/in-process-engine.test.js` cover: startGame returns required fields with non-empty actions; "Start the Game" buttons are emitted as the first legal actions; applying both Start clicks transitions to setup phase with hand size growth and "Keep Hand" prompts; full setup turn drives Start → Keep Hand → choose house → End Turn → confirm Yes → activePlayer flips to player2; closeGame clears engine map and a WeakRef to the underlying Game can still be observed but the engine has no strong reference; input validation rejects missing decks, non-integer seed, unknown gameId, unknown action kind. All 30 node tests green (19 protocol + 1 smoke + 10 in-process-engine). `npm install --no-audit --no-fund` was run inside `keyteki/` so its `server/game/game.js` can resolve `underscore` / `moment` / `winston` from `keyteki/node_modules`. CI workflow updated: a new step `Install keyteki engine dependencies` runs `npm install --no-audit --no-fund --omit=optional` inside `keyteki/` before `npx vitest run`.

**Why it stopped here:** Natural per-task boundary; 1-002 in REVIEW, awaiting verdict before moving 1-003 to active.

## Blockers

- **REQ-003 (live thecrucible.online deployment)** — needs coordination with keyteki maintainers via Discord `#development`. Captured as Phase 9 task `9-001-coordinate-with-keyteki-maintainers.md`. Not blocking phases 1-8.

## Recent Decisions

| Decision | Rationale | Date |
|---|---|---|
| `npm install` in `keyteki/` (full deps, no save) — not a per-package selective install | `keyteki/server/game/` requires `underscore`, `moment`, `winston`; selective install would diverge from upstream lockfile and risk subtle version skew | 2026-05-05 |
| CI installs keyteki deps with `--omit=optional --no-audit --no-fund` before `npx vitest run` | Vitest now runs integration tests that import `keyteki/server/game/game.js`; CI must mirror local | 2026-05-05 |
| Commit + merge per phase boundary on `feat/phase-N-…` branches with `--no-ff` | User feedback (2026-05-05): keep phase boundaries visible in git history; avoid accumulating dirty state into the next phase | 2026-05-05 |
| Pre-commit's mypy hook delegates to local `uv run mypy` (cd python && ...) | mypy resolves layer-relative paths from `python/pyproject.toml`; running from repo root would not | 2026-05-05 |
| `default_language_version: node: system` in `.pre-commit-config.yaml` | nodeenv prebuilt `v22` archive is not resolvable here; system node 20.x is sufficient for prettier/eslint hooks | 2026-05-05 |
