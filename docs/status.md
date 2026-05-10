---
updated: 2026-05-10T15:30:00Z
mode: BUILD
phase: 6
---

## Current State

**Mode:** BUILD
**Active task:** none — closure-barrier fully closed (6-002c phases 1+2 shipped; 3 regression tests). 6-007 soak no longer crashes but blocks on blob-IPC throughput (zero episodes complete in 35min). Filed 6-002d as the next gating task.
**Tasks in review:** 6-009b, 6-009c, 6-006b, 6-002c; 6-006 (older, unchanged)
**Phase:** 6 of 11 — MCTS + AlphaZero
**PRD status:** Approved (REQ-021 added 2026-05-06)
**Architecture status:** Approved (ADR-010 reflects path B closure-barrier limitation)
**Branch tip:** `feat/phase-6-search-time-game-model` at `e5c111d` (docs refresh; 6-002c moved to review). Working tree clean except for ambient artifact noise (eval reports, latency micro-bench JSON, run dirs).

## Resume Here

Next: tackle **6-002d** (blob-snapshot IPC throughput). With the closure-barrier
fully closed, the gpu-host soak now runs cleanly but never emits an
episode — workers spend 100% of their wall time in
`MctsPolicy.expand → snapshot → _await_event` parsing multi-MB JSON blobs.
GPU stays at 0%. Read `docs/tasks/backlog/6-002d-blob-ipc-throughput.md`
for diagnosis transcript and three optimization candidates (delta snapshots,
msgpack framing, server-side opaque-ID cache).

When 6-002d lands, the 6-007 retry is one ssh command:
`ssh gpu-host 'bash /tmp/run-6-007.sh'`. Branch, config, env, launcher
all in place.

gpu-host facts (already verified):
- pyenv 3.12.7 + nvm node v22.22.2 installed; `uv-sync-once.sh` activates them.
- 32 cores, RTX 4000 Ada (20 GB), torch 2.7.1+cu118 with CUDA available.
- `~/helper-bot` checkout was at `4ef1798` at session end. Update the remote
  with `git push gpu-host HEAD:feat/phase-6-search-time-game-model`
  before re-running the soak.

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

**What was done (2026-05-10 13:30 → 15:00 UTC, 6-002c phase-2 + 6-007 retry + 6-002d filed):**

- **6-002c phase-2 fix shipped (commit `f359c2d`):** `_rebindClosures` no longer
  falls through to `_reevalClosure` for `self-method-no-args` closures whose
  owner can't be located in the referrer graph. Previously, the eval'd
  `() => this.checkForPhaseEnding()` would bind `this` to the SimpleStep
  itself (which lacks the method) and crash at runtime. Now the closure is
  left undefined and the existing SimpleStep prune fires.
- 1 new vitest regression: depth-3 DFS from a 5-action seed-100 state must
  complete with 0 failures (was 6+ failures before fix). Total Node tests
  now 77/77.
- Local Python MctsPolicy(simulations=200) repro: was failing 0 successful
  steps; now 8/8 successful steps with zero worker.error.
- **6-007 soak retry (commit `7d8e9a3`, then `4ef1798`):** with the closure-
  barrier closed, the soak runs cleanly — but at production sims (32, 200) and
  even at smoke sims (16, 4 workers) it produces ZERO `worker.episode_completed`
  events in 30+ minutes of wall time. Workers are CPU-busy continuously,
  bridge is alive, no errors fire — they're just stuck in MCTS expand IPC.
- **Diagnosis:** workers all park in
  `MctsPolicy.expand → snapshot → _await_event → parse_frame` with the bridge
  in V8 GC churn (mmap/munmap dominating its syscall profile). Each MCTS
  rollout costs 4 IPC roundtrips × multi-MB JSON blob serialization. GPU at 0%
  because workers never get out of IPC long enough to dispatch a forward pass.
- Filed **6-002d** at `docs/tasks/backlog/6-002d-blob-ipc-throughput.md` with
  the full diagnosis transcript and three optimization candidates (delta
  snapshots, msgpack, server-side opaque-ID cache).

**Test counts at session close:** Node 77/77 (was 76); Python unit 462/462;
import-linter 2/2.

**Why it stopped here:** Throughput optimization is its own multi-step task;
the closure-barrier diagnosis was the first ask and it's now fully closed.

**What was done (2026-05-10 02:00 → 02:15 UTC, 6-002c first-phase + 6-007 attempted):**

- Synced branch to gpu-host (configured `receive.denyCurrentBranch=updateInstead`,
  added `gpu-host` SSH remote, pushed). Verified 462/462 unit + 74/74 Node
  tests pass on gpu-host; torch+CUDA OK.
- Wrote `python/configs/train.alphazero.1h-stability.yaml` (8 workers, 200 sims,
  50k replay, 1000-step ckpt cadence) and committed at `4637fa3`.
- 1h soak run #1: failed with `MODULE_NOT_FOUND` for `_seeded-random.js` — workers
  were spawning the bridge under system Node 12 instead of nvm Node 22.
- 1h soak run #2 (with `--node /root/.nvm/versions/node/v22.22.2/bin/node`):
  failed with `illegal-action: this.continueFunc is not a function` on every
  game start. 4246 worker.error events / 0 successful episodes in ~5 min.
- Diagnosed locally with a pure-Node DFS reproducer + a Python MctsPolicy
  reproducer. Three sequential failure modes identified; first two fixed.
- **Fix 1 (shipped):** prune `SimpleStep` from restored `GamePipeline` when
  `typeof continueFunc !== 'function'`. Path B's `_isInertPrompt` only handled
  `HandlerMenuPrompt` before; SimpleStep instances serialize without their
  closure and would crash with "continueFunc is not a function" on the next
  pipeline `continue()`.
- **Fix 2 (shipped):** prune `HandlerMenuPrompt` when `properties` is missing or
  when none of `handlers` / `cardHandler` / `choiceHandler` are present.
  Without this, post-restore house-pick clicks crashed with
  "Cannot read properties of undefined (reading '0')".
- **Failure 3 (filed):** `this.checkForPhaseEnding is not a function`. Root cause
  is in `_rebindClosures` — `_pickClosureThis` reattaches the rebuilt closure
  to the wrong owner (often `Game`) instead of the `ActionWindow` that owns
  the method. Documented in `docs/tasks/backlog/6-002c-closure-barrier-deep-rebind.md`.
- Net effect on the MctsPolicy local repro: failure point moved from step 0
  → step 5 (across 3 seeded runs). Two new vitest regression tests added
  (`node/test/unit/bridge/blob-snapshot-prune-regression.test.js`).

**Test counts at session close:**
- Node: 76/76 (was 74; +2 prune regression).
- Python unit: 462/462 (unchanged).
- Import-linter contracts: 2/2 kept.

**Why it stopped here:** Phase-3 closure-barrier fix needs `_rebindClosures`
instrumentation + a more nuanced owner-detection heuristic; that's tractable
but multi-step. Stopping after shipping the first two fixes + diagnostic
backlog file so 6-002c can resume cleanly.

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
