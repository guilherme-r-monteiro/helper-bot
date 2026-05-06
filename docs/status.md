---
updated: 2026-05-05T23:30:00Z
mode: BUILD
phase: 4
---

## Current State

**Mode:** BUILD (Phase 3 closed; Phase 4 about to start on a fresh `feat/phase-4-eval-harness` branch)
**Active task:** none — Phase 4 first task is `4-001-evaluate-bot-usecase.md` in backlog
**Phase:** 4 of 11 — Evaluation harness (REQ-005 acceptance gate: heuristic vs random ≥ 95% over 200 games; also unblocks 4-006 observation enrichment)
**Completed in Phase 3:** 3-001 (IReplayStore + Episode JSONL), 3-002 (JsonlReplayStore disk adapter), 3-003 (`helperbot replay <id>` CLI), 3-004 (engine adapters write replays), 3-005 CHECKPOINT (signed off 2026-05-05)
**Branch tip:** Phase 3 merged to `main` with `--no-ff`; Phase 4 branch will be cut from main.

## Resume Here

Start Phase 4 by:

1. `git checkout main` (Phase 3 already merged)
2. `git checkout -b feat/phase-4-eval-harness`
3. Read `docs/tasks/backlog/4-001-evaluate-bot-usecase.md`, move it to `active/`, and implement.
4. Phase 4 task chain: 4-001 (`evaluate_bot` use case) → 4-002 (eval report dataclass + JSON) → 4-003 (`helperbot evaluate` CLI) → 4-004 (REQ-005 acceptance gate: heuristic vs random ≥ 95% over 200 games) → 4-005 (HUMAN CHECKPOINT — eval harness quality).
5. **Side track:** 4-006 (enrich observation for heuristic) is the unblocker for 4-004 — the v1 observation lacks the in-play creatures, opponent ready amber, and per-card legality the heuristic needs to clear the 95% bar. Decide ordering: do 4-006 before 4-004, or run 4-004 once with v1 observation to baseline and then again after 4-006.

## Phase 3 Recap

**What shipped:**
- `IReplayStore` Protocol (write/read/list/path_for) and `ReplayId` NewType in the application layer.
- `Episode.to_jsonl_lines()` generator and `Episode.from_jsonl_lines()` classmethod with property-based round-trip test (hypothesis, 100 examples).
- `JsonlReplayStore` disk adapter with atomic write (`<id>.jsonl.tmp` → `os.replace`), sorted `list()`, `[A-Za-z0-9_-]+` replay_id validation to block path traversal.
- `helperbot replay <game-id>` CLI: `--no-interactive` dump and line-based interactive loop (n / p / q / EOF). Renders state hash prefix, mcts_visits, action wire form (with `cardName`, `house`, `cardType`, `location`, `player`), reward.
- `HeadlessEngineAdapter(replay_store=...)` records every closed game as an Episode. Replay-write failures are caught and logged so the calling code is not affected. Adapter without a store still works.

**Empirical engine-correctness check (from 3-005 sign-off):** in a recorded 1,358-step random-vs-random game, every off-house hand click (536 of them) was a state-hash no-op. The keyteki engine silently rejected every illegal move. Confirms engine correctness; surfaces that the v1 observation forces policies to spam-click (~80% of `click_card` actions are no-ops). This is the same gap tracked in `4-006-enrich-observation-for-heuristic.md`.

**Test totals at Phase 3 end:** 212 non-slow tests, 100% coverage on tracked layers (domain, application, infrastructure.policies, infrastructure.cli); ruff/format/mypy/lint-imports all green.

## Blockers

- **REQ-003 (live thecrucible.online deployment)** — needs coordination with keyteki maintainers via Discord `#development`. Captured as Phase 9 task `9-001-coordinate-with-keyteki-maintainers.md`. Not blocking phases 4-8.

## Recent Decisions

| Decision | Rationale | Date |
|---|---|---|
| Phase 3 closed at 3-005 sign-off without a no-op marker on the replay viewer | User confirmed they don't need to verify replays manually going forward; engine correctness was already validated empirically. The 4-006 observation enrichment will eliminate spam-click no-ops at the source | 2026-05-05 |
| Empirical engine-correctness check during 3-005 sign-off | Compared `players[*].activeHouse` to action `house` and pre/post `state_hash` across 1,358 steps — 0 illegal moves accepted, 536 off-house clicks all silently no-op'd. Proves the engine is correct without needing extra in-engine asserts | 2026-05-05 |
| `_GameRecord.build_episode()` derives Outcome from Terminal: None winner -> DISCONNECTED, "internal" reason -> INTERNAL_ERROR, else WINNER | Engine adapter records games from the engine's perspective, not the bot's; the recording's Outcome is a coarse engine-status flag, not a bot reward | 2026-05-05 |
| Phase 2 closed at CHECKPOINT 2-008 with the heuristic-vs-random smoke matchup descoped to Phase 4 | The acceptance bar required richer observation than v1 ships; rule-design isn't the gap. Tracked in 4-006 + 4-004 to be re-evaluated under the eval harness | 2026-05-05 |
| Adopt crucibot's `rateMove()` linear scorer + decision-category taxonomy as the heuristic baseline (in 4-006), without vendoring code or copying its mutable god-class design | Independent prior art validates that 2-006's 0/20 loss is an observation-richness gap, not a rule-design gap; provides a starting weight set that 4-004's 200-game eval can re-tune | 2026-05-05 |
| Commit + merge per phase boundary on `feat/phase-N-…` branches with `--no-ff` | User feedback: keep phase boundaries visible in git history; avoid accumulating dirty state into the next phase | 2026-05-05 |
