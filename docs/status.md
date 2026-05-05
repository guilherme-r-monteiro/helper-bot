---
updated: 2026-05-05T19:00:00Z
mode: BUILD
phase: 1
---

## Current State

**Mode:** BUILD (Phase 1 starting)
**Active task:** none yet — next is `docs/tasks/backlog/1-001-jsonl-protocol-spec.md`
**Phase:** 1 of 11 — E2E gateway (random-vs-random end-to-end through keyteki)
**PRD status:** In Review (architecturally consumed)
**Architecture status:** In Review (7 ADRs accepted)

## Resume Here

Move `docs/tasks/backlog/1-001-jsonl-protocol-spec.md` to `docs/tasks/active/` and begin BUILD on it. Phase 1 ends when `helperbot play headless --player-a random --player-b random` completes a real keyteki game (the E2E gateway). All Phase 1 work goes on the `feat/phase-1-e2e-gateway` branch and is merged to `main` with `--no-ff` after the Phase 1 checkpoint signs off.

## Last Session

**What was done:** Phase 0 closed. All 8 task files (0-001 through 0-008) are in `docs/tasks/completed/`. Toolchain wired (uv/ruff/mypy/pytest with 80% scoped coverage gate; npm/eslint/prettier/vitest; keyteki pinned at upstream `d52c69bb`; CI parallel jobs; pre-commit hooks; import-linter contracts for hexagonal layers + ADR-002 torch exception). Verification chain green; HUMAN CHECKPOINT 0-008 signed off by developer. Phase 0 was committed on `feat/phase-0-foundations` and merged to `main` with `--no-ff`.

**Why it stopped here:** Natural phase boundary. Awaiting BUILD kickoff on Phase 1 task 1-001.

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
