---
updated: 2026-05-05T22:00:00Z
mode: BUILD
phase: 3
---

## Current State

**Mode:** BUILD (Phase 3 about to start on a fresh `feat/phase-3-replay-system` branch)
**Active task:** none — Phase 2 closed; Phase 3 first task is `3-001-replay-store-port.md` in backlog
**Phase:** 3 of 11 — Replay store + viewer CLI (the first phase whose payoff is "watch a bot game end-to-end")
**Completed in Phase 2:** 2-001 through 2-008 (CHECKPOINT signed off 2026-05-05)
**Branch tip:** Phase 2 merged to `main` with `--no-ff`; Phase 3 branch will be cut from main.

## Resume Here

Start Phase 3 by:

1. `git checkout main && git pull` (or just `git checkout main` since we're local-only)
2. `git checkout -b feat/phase-3-replay-system`
3. Read `docs/tasks/backlog/3-001-replay-store-port.md`, move it to `active/`, and implement.
4. Phase 3 task chain: 3-001 (port) → 3-002 (JSONL adapter) → 3-003 (replay viewer CLI `helperbot replay <id>`) → 3-004 (engine adapters write replays) → 3-005 (HUMAN CHECKPOINT — eyeball a recorded random-vs-random game).
5. Phase 3 payoff: at 3-005 you run `helperbot replay <game-id>` against a recorded random-vs-random match and step through it interactively. That is the first time the bot's behavior is human-watchable in this project.

## Phase 2 Recap

**What shipped:**
- Domain layer: `Action`/`ActionKind`, frozen `GameState` with SHA-256 `content_hash`, `Outcome`/`TerminalReason` enums, `Episode`/`EpisodeStep`, `Reward` NewType, `terminal_reward` (the only Reward producer in production code).
- Policy contract: `Policy` `@runtime_checkable` Protocol + `MctsVisits` frozen dataclass.
- Encoding: `CardId` NewType, `EncodingSchema` + `FeatureLayout` (deterministic JSON), `Observation` + `PerPlayerObservation`, pure `encode(state, schema) -> Observation`. `scripts/build_state_encoder.py` produces a 2,572-card byte-deterministic `state-encoder.json`.
- Baseline policies: `RandomPolicy` (numpy `Generator`, `from_seed` factory), `HeuristicPolicy` (rule-based scorer over click decisions).
- CLI: `helperbot coverage-check` subcommand for REQ-007 (encoder schema vs keyteki packs).
- Sign-off committed; CHECKPOINT 2-008 closed.

**Known limitations carried into Phase 4:**
- HeuristicPolicy underperforms RandomPolicy in head-to-head smoke matchups because the v1 observation lacks in-play creatures, opponent ready amber, and per-card legality. Tracked by backlog tasks `4-006-enrich-observation-for-heuristic.md` and `4-004-req-005-acceptance-heuristic-vs-random.md`. The 95%-vs-random gate is properly evaluated in Phase 4 with the eval harness, not in Phase 2.

## Blockers

- **REQ-003 (live thecrucible.online deployment)** — needs coordination with keyteki maintainers via Discord `#development`. Captured as Phase 9 task `9-001-coordinate-with-keyteki-maintainers.md`. Not blocking phases 3-8.

## Recent Decisions

| Decision | Rationale | Date |
|---|---|---|
| Phase 2 closed at CHECKPOINT 2-008 with the heuristic-vs-random smoke matchup descoped to Phase 4 | The acceptance bar required richer observation than v1 ships; rule-design isn't the gap. Tracked in 4-006 + 4-004 to be re-evaluated under the eval harness | 2026-05-05 |
| Adopt crucibot's `rateMove()` linear scorer + decision-category taxonomy as the heuristic baseline (in 4-006), without vendoring code or copying its mutable god-class design | Independent prior art validates that 2-006's 0/20 loss is an observation-richness gap, not a rule-design gap; provides a starting weight set that 4-004's 200-game eval can re-tune | 2026-05-05 |
| Numpy >= 2.0 added to runtime deps via task 2-005 | RandomPolicy + (future) encoder tensorization both want a single seedable RNG abstraction; numpy is the project's preferred numerical library and is allowed everywhere outside the torch ADR-002 exception | 2026-05-05 |
| `EncodingSchema` JSON is canonical (`indent=2, sort_keys=True`) so `to_json` ↔ `from_json` is byte-exact for diff/git review | ADR-003 says the schema is shipped alongside ONNX bundles; byte-determinism makes "did the schema change?" a `git diff` question instead of a parser one | 2026-05-05 |
| Commit + merge per phase boundary on `feat/phase-N-…` branches with `--no-ff` | User feedback: keep phase boundaries visible in git history; avoid accumulating dirty state into the next phase | 2026-05-05 |
