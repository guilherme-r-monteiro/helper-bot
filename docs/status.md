---
updated: 2026-05-05T20:30:00Z
mode: BUILD
phase: 1
---

## Current State

**Mode:** BUILD (Phase 1 awaiting HUMAN CHECKPOINT on `feat/phase-1-e2e-gateway`)
**Active task:** `docs/tasks/active/1-008-CHECKPOINT-engine-gateway-green.md` — sign-off pending
**Phase:** 1 of 11 — E2E gateway (random-vs-random end-to-end through keyteki) — **complete pending sign-off**
**PRD status:** In Review (architecturally consumed)
**Architecture status:** In Review (7 ADRs accepted)

## Resume Here

Read `docs/tasks/active/1-008-CHECKPOINT-engine-gateway-green.md`. Tick the four `## Sign-off` boxes after eyeballing one replay artifact (e.g. `node/test/e2e/_artifacts/random-vs-random-seed-1.jsonl`), confirming `ps aux | grep '[e]ngine-bridge.js'` is empty, and looking over the atomic commit list. Set the sign-off date. Then `mv docs/tasks/active/1-008-CHECKPOINT-engine-gateway-green.md docs/tasks/completed/`, merge `feat/phase-1-e2e-gateway` into `main` with `--no-ff`, and bump this status to phase 2 (`mv docs/tasks/backlog/2-001-domain-types.md docs/tasks/active/`).

## Last Session

**What was done:** Phase 1 closed except for the human checkpoint. Tasks 1-002 → 1-007 implemented and reviewed in REVIEW agents (all PASS). Final state — Node side: `node/src/bridge/in-process-engine.js` wraps a real `keyteki` `Game` (lifted from `gameflowwrapper.js`); `engine-bridge.js` is a stdio JSONL loop that Math.random-patches per `start_game` seed; `_card-data.js` loads packs deterministically and converts the wire-format card-id arrays to keyteki deck shape; E2E test drives 5 seeds random-vs-random to terminal in 4s. Python side: `IGameEngine` Protocol (`@runtime_checkable`) at `application/ports/game_engine.py`; `HeadlessEngineAdapter` spawns the bridge over stdio with frame timeout, `error` events lift to `GameAbortedError`, integration test mirrors the Node E2E across the same 5 seeds. Subprocess recycling per ADR-006: `recycle_after_games` (default 200) plus an `on_recycle(count)` callback; auto-recycle on dead-subprocess detection at next `start_game`; 500-game stress test with `recycle_after_games=50` passes in 179s with internal-error rate < 1%. Replay JSONL artifacts captured both sides; gitignored. Total: 43 node tests + 43 python non-slow tests + 1 python slow stress, all green; ruff/format/mypy/eslint/prettier clean; import-linter contracts kept; CI workflow updated to install keyteki engine deps before vitest.

**Why it stopped here:** Phase 1 CHECKPOINT (`1-008`) is explicitly a human-validation gate per the task's own "Notes" — the BUILD agent must not auto-complete it.

## Blockers

- **Phase 1 sign-off** — Guilherme to inspect a replay artifact, tick the four sign-off boxes in `docs/tasks/active/1-008-CHECKPOINT-engine-gateway-green.md`, then merge to `main` with `--no-ff` to start Phase 2.
- **REQ-003 (live thecrucible.online deployment)** — needs coordination with keyteki maintainers via Discord `#development`. Captured as Phase 9 task `9-001-coordinate-with-keyteki-maintainers.md`. Not blocking phases 2-8.

## Recent Decisions

| Decision | Rationale | Date |
|---|---|---|
| InProcessEngine enumerates active player's hand + in-play during ActionWindow even though `selectableCards` is empty there | Without this, random play could only ever click "End Turn" — games never terminated. With it, the 5-seed random-vs-random gateway passes in 4s | 2026-05-05 |
| Bridge patches `Math.random` with a `mulberry32` PRNG seeded by the start_game frame's `seed` | Required for "rerunning with the same seed produces the same outcome" — keyteki's shuffle/draw uses `Math.random` and was previously the source of cross-run variance | 2026-05-05 |
| `HeadlessEngineAdapter` auto-recycles on dead-subprocess detection at next `start_game` (vs requiring caller to recreate the adapter) | Keeps caller code simple — recycle is "non-blocking from the caller's perspective" per ADR-006; combined with the per-N-games threshold, the same code path covers both planned and unplanned recycles | 2026-05-05 |
| `npm install` in `keyteki/` (full deps, no save) — not a per-package selective install | `keyteki/server/game/` requires `underscore`, `moment`, `winston`; selective install would diverge from upstream lockfile and risk subtle version skew | 2026-05-05 |
| CI installs keyteki deps with `--omit=optional --no-audit --no-fund` before `npx vitest run` | Vitest now runs integration tests that import `keyteki/server/game/game.js`; CI must mirror local | 2026-05-05 |
| Commit + merge per phase boundary on `feat/phase-N-…` branches with `--no-ff` | User feedback (2026-05-05): keep phase boundaries visible in git history; avoid accumulating dirty state into the next phase | 2026-05-05 |
