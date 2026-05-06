---
updated: 2026-05-05T23:55:00Z
mode: BUILD
phase: 5
---

## Current State

**Mode:** BUILD (Phase 4 closed; Phase 5 to start on a fresh `feat/phase-5-neural-policy` branch)
**Active task:** none — Phase 5 first task is `5-001-neural-policy-network.md` in backlog
**Phase:** 5 of 11 — Neural policy network (PyTorch model definition + replay buffer + training skeleton)
**Completed in Phase 4:** 4-001 (`EvaluateBot` + `EvaluationReport` + Wilson CI), 4-002 (`DiskEvaluationStore` Markdown + JSON), 4-003 (`helperbot evaluate` CLI), 4-006 (Node bridge `inPlay` / `opponentAmber` / `houseCardCounts` + per-action `playable`; ported decision-level scorer with new `score_play_creature_over_artifact`/`score_reap`/`score_fight_amber_target` rules; smoke matchup unskipped at 80% floor), 4-004 (REQ-005 acceptance: 200/200 wins, 95% CI [98.12%, 100.00%] — committed under `evaluations/req-005-heuristic-vs-random/`), 4-005 CHECKPOINT (signed off 2026-05-05)
**Branch tip:** Phase 4 to be merged to `main` with `--no-ff`; Phase 5 branch will be cut from main.

## Resume Here

Start Phase 5 by:

1. `git checkout main` (Phase 4 already merged)
2. `git checkout -b feat/phase-5-neural-policy`
3. Read `docs/tasks/backlog/5-001-neural-policy-network.md`, move it to `active/`, and implement.
4. Phase 5 task chain: 5-001 (neural policy network shape) → 5-002 (impl) → 5-003 (replay buffer) → 5-004 (checkpoint store) → 5-005 (run recorder + metrics) → 5-006 (`train_policy` skeleton) → 5-007 (reproducibility test) → 5-008 (HUMAN CHECKPOINT — training works).

## Phase 4 Recap

**What shipped:**

- `EvaluateBot` use case: alternating-first-mover N-game matchup with active-player routing via `state["activePlayer"]`. Per-state-hash action blacklist breaks deterministic no-op loops where the engine optimistically marks a card `playable: True` but rejects subsequent clicks (e.g., the second Anger-in-hand pattern).
- `EvaluationReport` / `WilsonInterval` / `SideBreakdown` frozen domain dataclasses with invariants. Pure Wilson-score 95% CI in `_statistics.py` matches reference within 1e-9.
- `DiskEvaluationStore`: atomic `.tmp` + `os.replace` writes for both Markdown and JSON. Eval IDs validated against `[A-Za-z0-9_-]+` to block path traversal.
- `helperbot evaluate` argparse CLI with built-in policy registry (`random`, `heuristic`); accepts `--player-a`, `--player-b`, `--games`, `--seed`, `--deck-pool`, `--output-dir`, `--eval-id`, `--node`, `--bridge-script`. Unknown policy → exit 2.
- Node bridge `_summarizeState` per-player slice gained `inPlay` (uuid/cardId/name/type/house/power/amber/exhausted/ready), `opponentAmber` (sum of `hasAmber` across opponent in-play creatures), `houseCardCounts` (hand cards by house — used at house-pick time before hand cards are surfaced as `click_card` actions). Each `click_card` action gained `playable: bool`.
- Decision-level heuristic rules ported (informed by crucibot's `rateMove`, no code copied): `score_play_creature_over_artifact`, `score_reap` (creature ready × (own_amber + 1)), `score_fight_amber_target` (creature ready × opponent_amber). `score_house_pick` ranks houses by `(hand_count + 2 × ready_in_play_count) × 4`. `score_card_click` floors any `playable: False` action to `SCORE_UNPLAYABLE_CLICK = 0` (below `SCORE_END_TURN = 10`).

**Empirical results:**

- Smoke matchup (20 games heuristic vs random): 20/20 wins (was 0/20 before 4-006).
- REQ-005 acceptance (200 games heuristic vs random): 200/200 wins, 95% CI [98.12%, 100.00%], avg game length 192.6 steps. First-mover heuristic 100/100, second-mover heuristic 100/100. Ran in ~68 seconds. Committed evidence at `evaluations/req-005-heuristic-vs-random/report.{md,json}` (gitignored elsewhere; carve-out via `!evaluations/req-005-heuristic-vs-random/`).

**Test totals at Phase 4 end:** 322 non-slow tests, 97.39% project coverage; 100% line coverage on `helperbot.infrastructure.policies`; ruff/format/mypy/lint-imports/Node-vitest all green (43/43 Node tests).

## Blockers

- **REQ-003 (live thecrucible.online deployment)** — needs coordination with keyteki maintainers via Discord `#development`. Captured as Phase 9 task `9-001-coordinate-with-keyteki-maintainers.md`. Not blocking phases 5-8.

## Recent Decisions

| Decision | Rationale | Date |
|---|---|---|
| `EvaluateBot` carries a per-state action blacklist that resets on state-hash change | Without it, deterministic policies (heuristic) loop forever on engine-rejected `playable: True` actions; first 200-game eval ran for 19 minutes and recorded all draws. Mirrors the smoke driver pattern from 2-006 | 2026-05-05 |
| Heuristic at house-pick time ranks houses by `hand_count + 2 × ready_in_play_count` | Without `ready_in_play_count`, the bot played one card per turn (the only card matching a freshly picked house) and never reaped its in-play creatures; weighting reap potential 2× hand size empirically broke this trap (0/20 → 20/20 → 200/200) | 2026-05-05 |
| `evaluations/req-005-heuristic-vs-random/` carved out of `.gitignore` for committed acceptance evidence | The architecture says `evaluations/` is gitignored; REQ-005's 200-game acceptance report needs to be committed as the strength-claim primary source | 2026-05-05 |
| Phase 4 task verification commands include the full non-slow suite plus ruff/mypy/lint-imports, not just the per-file pytest | Per-file pytest runs trip the project-wide `--cov-fail-under=80` gate even though the full suite stays at >97% coverage; the broader invocation is the actual quality gate (mirrors 2-006 convention) | 2026-05-05 |
| Phase 4 ordering: 4-006 before 4-004 (not parallel, not deferred) | 4-004's 200-game acceptance run would burn ~30 minutes on a known-failing v1 observation; doing 4-006 first means 4-004 gets a single authoritative run | 2026-05-05 |
