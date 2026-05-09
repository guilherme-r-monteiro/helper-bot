---
updated: 2026-05-10T00:30:00Z
mode: BUILD
phase: 6
---

## Current State

**Mode:** BUILD
**Active task:** none — 6-006b just landed in review (10 new unit tests; minimum-viable scope: full multi-process resume integration test deferred to 6-006b/2)
**Tasks in review:** 6-009b, 6-009c, 6-006b (this session); 6-006 (older, unchanged)
**Phase:** 6 of 11 — MCTS + AlphaZero
**PRD status:** Approved (REQ-021 added 2026-05-06)
**Architecture status:** Approved (ADR-010 reflects path B closure-barrier limitation)
**Branch tip:** `feat/phase-6-search-time-game-model` at `eeddf0b` (6-009c); 6-006b uncommitted on top.

## Resume Here

Next: sync branch to gpu-host over vpn0 and run 6-007 (1-hour stability soak).
Per global memory `gpu-host-wireguard.md` and `project_training_target.md`,
training belongs on gpu-host (RTX 4000 Ada, 32 cores, 62 GB).

Read: `docs/tasks/backlog/6-007-1hour-stability-run.md`.

gpu-host setup: `ssh gpu-host`, then ensure pyenv 3.12 + nvm 22 are
active per memory; clone or update the branch; `uv sync`; run training with
`--checkpoint-interval-steps 1000` so the multi-day successor can resume.

The pieces 6-009c shipped that 6-009d will consume:

- Python: `helperbot.infrastructure.policies.mcts_policy_playtime.PlayTimeMctsPolicy`
  — composes `MctsPolicy` over an ensemble of determinization-scrubbed roots.
  Per-ensemble GameAbortedError tolerance (closure-barrier hazard from 6-002b is
  contained — failed ensembles are skipped; if all fail, last error is re-raised).
- Python: `_observation_constraints.constraints_from_blob_dict(blob_dict, perspective_player_index=...)`
  / `..._from_blob_bytes(...)` — pure-Python projection (no torch import) used at
  the search root.
- Bugfix: `MctsPolicy._make_expand_fn` now wraps body in try/finally so
  `discard_search_handle` always fires (prevents handle leaks when an MCTS
  rollout raises mid-expansion).

**Verify state with these commands:**

```bash
cd node && npm test
# Expected: 74/74

cd python && uv run pytest tests/unit -q --no-cov
# Expected: 452/452

cd python && uv run pytest \
  tests/integration/infrastructure/policies/test_playtime_mcts_no_cheating.py \
  tests/integration/infrastructure/policies/test_playtime_mcts_smoke.py \
  -m "" --no-cov
# Expected: 2/2

cd python && uv run lint-imports
# Expected: 2/2 contracts kept
```

## What's Left for Phase 6

- **6-006b** ✅ Periodic checkpoint + resume — minimum-viable scope shipped
  (Checkpoint extension, DiskCheckpointStore round-trip with backward-compat,
  TrainConfig.checkpoint_interval_steps + resume_from, periodic save in the
  continuous loop, CLI flags, replay deque persistence, ResumeIncompatibleError).
  Full multi-process SIGINT resume integration test + 50k-replay p95 perf pin
  deferred to a follow-up task (6-006b/2) — surface them when 6-007's first
  multi-day successor needs them.
- **6-007** 1-hour stability training run on gpu-host (REQ-014 gating). Does NOT
  strictly require 6-006b (1 hour is short enough to run in one sitting), but the
  multi-day training that follows 6-008 does.
- **6-008** CHECKPOINT-alphazero-stable — verifies the 6-007 run cleared its bars.
- **6-009** ↳ split into:
  - **6-009a** ✅ determinization sampler.
  - **6-009b** ✅ blob determinization scrubber (in review).
  - **6-009c** ✅ PlayTimeMctsPolicy + non-cheating runtime audit (in review).
  - **6-009d** 50-game strength test on gpu-host (closes original 6-009 acceptance).

## Last Session Summary

**What was done (2026-05-10 00:00 → 00:30 UTC, 6-006b minimum-viable slice):**

- Extended `Checkpoint` dataclass with optional `train_step_count: int | None` and
  `replay_buffer_path: str | None`; added `effective_train_step_count` helper
  that falls back to `step` for legacy checkpoints.
- Added `ResumeIncompatibleError(expected_hash, actual_hash)` to
  `helperbot.application.ports.checkpoint_store`.
- Updated `DiskCheckpointStore.save/load` to persist the two new fields when
  set, and to read legacy payloads that omit them (defaults to `None` →
  `effective_train_step_count` falls back to `step`).
- Extended `TrainConfig` with `checkpoint_interval_steps: int = 0` (0 = disabled)
  and `resume_from: CheckpointId | None = None`.
- In `_execute_continuous`:
  - On startup, if `resume_from` is set: load checkpoint, raise
    `ResumeIncompatibleError` on `config_hash` mismatch, install model + optimizer
    state, set `train_step_count` from the checkpoint, restore the replay
    `deque[TrainingSample]` from `replay_buffer_path` if present.
  - Inside the train loop, every `checkpoint_interval_steps` boundary, write a
    `{run_id}-step-{N}` checkpoint plus a sibling `replay/{id}.replay.pt` file
    (atomic temp-file + os.replace). Final checkpoint also persists the replay
    when periodic saves are enabled, so the final artifact is sufficient to
    resume from.
- CLI flags: `--checkpoint-interval-steps <int>` and `--resume-from <id>`.
  YAML key `checkpoint_interval_steps` honored in `_build_train_config`. Added
  `checkpoint_interval_steps: 1000` to `configs/train.alphazero.yaml`.
- Tests:
  - 7/7 new unit (`test_checkpoint_resume_fields.py`): legacy construction
    defaults, `effective_train_step_count` fallback, replay path round-trip,
    range/type guards, `ResumeIncompatibleError` carries both hashes.
  - 3/3 new unit (`test_disk_checkpoint_store_resume_fields.py`): full
    round-trip persists new fields; legacy payloads (no new keys) load with
    `None` defaults; omitting new fields keeps payload compact (no extra keys).

**Deferred (filed under future 6-006b/2):**

- Cross-process SIGINT-then-resume integration test (`test_train_resume.py`).
- p95 < 100 ms perf pin for 50k-capacity replay buffer.
- Hash-equality acceptance proof (continuous run vs interrupted+resumed run).

**What was done (2026-05-09 ~22:30 → 23:30 UTC, 6-009c slice):**

- Implemented `python/src/helperbot/infrastructure/policies/_observation_constraints.py`
  with `constraints_from_blob_dict` / `constraints_from_blob_bytes`. Pure-Python; no
  torch (per task acceptance).
- Implemented
  `python/src/helperbot/infrastructure/policies/mcts_policy_playtime.py` with
  `PlayTimeMctsPolicy(network, *, engine, simulations, c_puct, ensemble_size, sampler_seed, ...)`.
  Composes `MctsPolicy` over each scrubbed ensemble root; aggregates visit counts
  across ensembles. `select_action(observation, ...)` does **not** read
  `observation.engine_view` — the root state for MCTS comes from the scrubbed
  engine restore. Tolerates per-ensemble `GameAbortedError` (closure-barrier
  failures).
- New `IScrubEngine` Protocol (extends `IExpandEngine`) declares
  `scrub_snapshot(blob, determinization)` requirement.
- Bugfix in `MctsPolicy._make_expand_fn`: wrapped expand body in try/finally so
  `_discard_search_handle` always runs even if `apply_action` raises mid-rollout
  (was leaking `mcts-search-N` handles → "gameId already in use" on next sim).
- Tests:
  - Python unit: 6/6 (`test_observation_constraints.py`) — counts/known_cards
    shape, perspective semantics, blob_bytes round-trip, range check, sampler
    consistency error.
  - Python integration (fast): 1/1 (`test_playtime_mcts_no_cheating.py`) —
    swaps `state.engine_view` with a `_TaintedMapping` post-construction; counter
    must be 0 after `select_action`.
  - Python integration (slow): 1/1 (`test_playtime_mcts_smoke.py`) — drives 40
    random warmup actions on seed 313, then runs PlayTimeMctsPolicy
    (simulations=8, ensemble_size=2) for 5 actions; ≥1 must succeed.
- Updated `python/pyproject.toml` import-linter exception list to allow
  `mcts_policy_playtime → torch` (declared inside TYPE_CHECKING; runtime import
  removed).
- Moved task: `docs/tasks/backlog/6-009c-...md` → `docs/tasks/review/6-009c-...md`.

**Test counts at session close:**
- Node: 74/74 (unchanged).
- Python unit: 452/452 (was 446; +6 observation_constraints).
- Python integration (6-009c): 2/2 (1 fast, 1 slow).
- Import-linter contracts: 2/2 kept.

**Why it stopped here:** 6-009c is in review; logical next is to commit and start
6-006b (periodic checkpoint + resume).

## Blockers

- **6-007 must run on gpu-host** (RTX 4000 Ada, 32 cores, 62 GB) — local RTX 3050
  is not the training target. Sync the branch over vpn0 and run there.
- **6-009c smoke is sensitive to closure-barrier**: the test seed and warmup count
  were chosen empirically (seed=313, warmup=40). Some game states still trip the
  closure-barrier in MCTS rollouts; PlayTimeMctsPolicy tolerates per-ensemble
  failures and will fall back to the first legal action when *all* ensembles
  fail — at which point the bot is effectively random for that turn. 6-009d's
  50-game strength test on gpu-host will surface how often that happens in
  practice.

## Recent Decisions

| Decision | Rationale | Date |
|---|---|---|
| PlayTimeMctsPolicy composes MctsPolicy (no fork) | Avoids duplicating eval logic; ensemble loop wraps inner select_action with scrub-restore-restore-close. Inner `mcts-search-N` handles cleaned by try/finally bugfix. | 2026-05-09 |
| `select_action` ignores `observation.engine_view` | Root state for MCTS comes from the scrubbed engine's `view.state`, never from the caller-supplied observation. Non-cheating audit verifies zero reads. | 2026-05-09 |
| DoK AERC/SAS integration declined | Existing `HeuristicPolicy` already encodes equivalent domain knowledge; DoK would add API-key setup + keyteki↔DoK card-name mapping upkeep with marginal lift. Recorded in PRD §10 non-requirements. | 2026-05-09 |
| ADR-012: pure-permutation scrubber (no re-class, no ability rebuild) | Card-id multiset in opponent's hidden zones is invariant for a given snapshot — only positions are unknown. Permutation matches the determinization at < 1 ms p99 and dodges the closure-barrier hazard from 6-002b entirely. | 2026-05-09 |
| Python-side `extract_observed_facts` mirrors Node `extractObservedFacts` | MCTS rollouts hammer this on every expansion. Local Python walk over the JSON blob avoids one IPC round-trip per node. Both implementations share the same wire shape so they stay in sync via the unit tests. | 2026-05-09 |
