---
updated: 2026-05-05T20:50:00Z
mode: BUILD
phase: 2
---

## Current State

**Mode:** BUILD (Phase 2 starting on `feat/phase-2-domain-layer`)
**Active task:** `docs/tasks/active/2-001-domain-types.md` — define `Action`, `GameState`, `Outcome`, `Reward`, `Episode` value objects
**Phase:** 2 of 11 — Domain layer (immutable, framework-free value objects)
**PRD status:** In Review (architecturally consumed)
**Architecture status:** In Review (7 ADRs accepted)

## Resume Here

`git checkout -b feat/phase-2-domain-layer` from `main`. Read `docs/architecture/README.md#domain-layer` and `docs/tech-stack/keyteki.md#game-class--key-methods-the-action-surface`. Then implement, in order: `python/src/helperbot/domain/action.py` (ActionKind enum + frozen Action dataclass + serializer), `domain/state.py` (frozen GameState with engine_view + content_hash), `domain/outcome.py` (Outcome and TerminalReason enums), `domain/episode.py` (Episode/EpisodeStep + terminal_reward fn per ADR-005), and `domain/errors.py` already exists from Phase 1 (extend if needed). Add unit tests under `python/tests/unit/domain/`. Verify `cd python && uv run pytest tests/unit/domain -v --cov=helperbot.domain --cov-report=term-missing && uv run lint-imports` — domain coverage must hit 100%, contracts kept.

## Last Session

**What was done:** Phase 1 closed. Guilherme signed off on the engine-adapter gateway checkpoint (`1-008`) after eyeballing replay artifacts and confirming "games look legit." Phase 1 covered: JSONL protocol parser/emitter (1-001), in-process keyteki engine wrapper (1-002), stdio JSONL bridge (1-003), Node random-vs-random E2E gateway across 5 seeds (1-004), Python `IGameEngine` port + `HeadlessEngineAdapter` (1-005), Python integration mirror (1-006), subprocess recycling per ADR-006 + 500-game stress test (1-007). Final state: 43 node tests + 43 python non-slow + 1 python slow (500-game stress in 179s with internal-error rate < 1%); ruff/format/mypy/eslint/prettier clean; import-linter contracts kept; replay JSONL artifacts captured both sides. Branch `feat/phase-1-e2e-gateway` ready to merge to `main` with `--no-ff`.

**Why it stopped here:** Phase boundary. Per user feedback, merge to main with `--no-ff` before starting next phase.

## Blockers

- **REQ-003 (live thecrucible.online deployment)** — needs coordination with keyteki maintainers via Discord `#development`. Captured as Phase 9 task `9-001-coordinate-with-keyteki-maintainers.md`. Not blocking phases 2-8.

## Recent Decisions

| Decision | Rationale | Date |
|---|---|---|
| Phase 1 signed off after eyeball-validation of replay artifacts ("games look legit") | REQ-014 floor evidenced by 500-game stress with <1% internal-error rate; replay JSONL human-inspected | 2026-05-05 |
| InProcessEngine enumerates active player's hand + in-play during ActionWindow even though `selectableCards` is empty there | Without this, random play could only ever click "End Turn" — games never terminated. With it, the 5-seed random-vs-random gateway passes in 4s | 2026-05-05 |
| Bridge patches `Math.random` with a `mulberry32` PRNG seeded by the start_game frame's `seed` | Required for "rerunning with the same seed produces the same outcome" — keyteki's shuffle/draw uses `Math.random` and was previously the source of cross-run variance | 2026-05-05 |
| `HeadlessEngineAdapter` auto-recycles on dead-subprocess detection at next `start_game` (vs requiring caller to recreate the adapter) | Keeps caller code simple — recycle is "non-blocking from the caller's perspective" per ADR-006; combined with the per-N-games threshold, the same code path covers both planned and unplanned recycles | 2026-05-05 |
| Commit + merge per phase boundary on `feat/phase-N-…` branches with `--no-ff` | User feedback (2026-05-05): keep phase boundaries visible in git history; avoid accumulating dirty state into the next phase | 2026-05-05 |
