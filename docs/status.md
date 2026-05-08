---
updated: 2026-05-08T02:30:00Z
mode: BUILD
phase: 6
---

## Current State

**Mode:** BUILD
**Active task:** none — picking up 6-009 (determinization sampler) next while 6-006 awaits user review of ADR-011
**Tasks in review:** none
**Recently completed (2026-05-07/08):** 6-002 MCTS policy, 6-002c batched MCTS, 6-003 self-play visits recording, 6-003a warm-start checkpoint, 6-004 AlphaZero loss, 6-004b MCTS data-collector CLI wiring, 6-005 eval-gated promotion, ADR-011 continuous-loop orchestration, 6-006a network distribution helper, 6-006b worker entry point
**Warm-start landed:** `runs/warm-start/v1/checkpoints/v1-final.pt` won 32/50 (64%) vs random in 50-game eval; manifest at `runs/warm-start/manifest.json` (committed)
**Phase:** 6 of 11 — MCTS + AlphaZero
**PRD status:** Approved (REQ-021 added 2026-05-06)
**Architecture status:** Approved (Search-Time Game Model section + REQ-021 row added 2026-05-06)
**Branch tip:** `feat/phase-6-search-time-game-model`

## Resume Here

1. **6-006 deferred pending user review of ADR-011.** The orchestration task has a lot of design surface (process model, replay buffer, eval cadence, shutdown) that ADR-004 named but did not bottom out. ADR-011 (`docs/decisions/011-continuous-loop-orchestration.md`, written 2026-05-08) pins those concretes: spawn-based multiprocessing, default `N=cpu//2-1` workers, `multiprocessing.Queue` of episode tuples, in-memory deque on the trainer (default 50k-step capacity), eval every 500 train steps, SIGINT-with-30s-grace shutdown. **Read ADR-011 and confirm before kicking off 6-006 multiprocess work** — the implementation then follows mechanically.
2. **6-006a landed (2026-05-08):** network distribution helper (`_network_distribution.publish_network` + `read_current_network_path`) with 8/8 unit tests.
3. **6-006b landed (2026-05-08):** worker entry point `run_one_episode(...)` in `_worker.py` — pure function, no multiprocessing dependencies, reads current_network → builds MctsPolicy → plays one self-play game → returns `WorkerEpisode`. 4/4 integration tests cover happy path, network reload, missing-symlink, engine-protocol validation. The 6-006c orchestration just needs to call this function inside a spawn-based worker loop.
4. **6-006c (multiprocess orchestration) remains the open piece** — needs spawn-based worker pool + multiprocessing.Queue + SIGINT handling per ADR-011. Suggest user reviews ADR-011 before this lands; the function-level contract is now nailed (worker = `run_one_episode` per-call; trainer = drain queue + train + eval gate every L steps).
2. **MCTS end-to-end smoke landed (2026-05-07 23:09 BRT):** `helperbot train --config configs/train.alphazero.smoke.yaml --seed 0` finished cleanly. 1 self-play game produced 251 samples (251 moves × 4 sims = ~1000 bridge snapshot/restore round-trips), final_loss=3.378 with all four components emitted on `trainer.step`. The 6-004b factory wiring is therefore exercised end-to-end against the real node bridge, not just stubs. New config `python/configs/train.alphazero.smoke.yaml` is the canonical "does the wiring still work" test.
3. **Deferred (per ADR-010):** 6-002b (true blob snapshot) — wait for 6-005/6-006 to reveal whether the action-replay snapshot cost remains the bottleneck once self-play episodes are in flight.
4. **DISCOVERIES from re-running tests/e2e/test_reproducibility.py (slow) on 2026-05-08:**
   - **(critical, fixed at 8f1e8ec):** the 6-004 alphazero_loss produced NaN on any multi-sample batch with variable legal-action counts. Padded action positions get logits=-inf via the network mask; log_softmax at those positions is -inf; soft_targets is 0 there; 0 × -inf = NaN. The unit tests passed because the toy fixture had uniform `_N_ACTIONS=3`; the MCTS end-to-end smoke passed because `batch_size=1` skips inter-sample padding. The fix is `log_probs.masked_fill(~action_mask, 0.0)` before the soft-target product, plus a regression test `test_alphazero_loss_handles_variable_action_counts_in_batch` (n_actions = [1, 2, 3, 5, 8] in one batch). After fix: smoke recipe reproduces healthy losses (policy 1.59 → 0.82 over 80 steps).
   - **(also fixed at 8f1e8ec):** `tests/e2e/test_reproducibility.py::_winrate_vs_random` built `deck_pool` inline from raw YAML paths instead of resolved card-ID arrays — fca0a3a only patched `_resolve_schema`. Replaced with `_resolve_deck_pool(...)` to mirror what the CLI does.
   - **Slow reproducibility test confirmed green at 8f1e8ec** — `pytest tests/e2e/test_reproducibility.py -v -m slow` passes in 147s with both fixes applied (two seed-identical smoke runs produce eval winrates within ADR-008's 2pp tolerance band).
   - **(ADR-011 §3 amendment, recorded 2026-05-08, committed at 93e0023):** while sketching 6-006c I realized workers can't push raw `EpisodeStep` to the queue and let the trainer re-encode — `EpisodeStep` doesn't carry per-step `legal_actions`, which the trainer needs for `net.encode_actions(...)`. Workers must encode samples inline at production time; queue carries `tuple[TrainingSample, ...]` (or equivalent) instead. ADR-011 amended; 6-006b's `WorkerEpisode` will need to be extended (or a 6-006c-time refactor) to carry encoded samples alongside the EpisodeStep tuple. Recommend reading the amendment before kicking off 6-006c.

## Last Session

**What was done (overnight 2026-05-06/07 → evening 2026-05-07):**

- 6-002c (batched MCTS) finished overnight: 13 unit tests, latency artifact, 8.5× speedup at sims=100/batch=32. Committed as `3afdd45`.
- 6-003a (warm-start checkpoint): manifest + integration test + runner script committed as `46a4f5d`; checkpoint produced 32/50 wins vs random.
- Three review tasks (6-002, 6-002c, 6-003a) verified and moved to `docs/tasks/completed/`; pre-existing reproducibility test fix committed as `fca0a3a`.
- 6-003 (RunSelfPlayEpisode adaptation): `_TrainingSample.mcts_visits` + `set_active_handle` wiring in `_play_one_game`; in-process stub-engine integration test. Committed as `f8c42b6`.
- 6-004 (AlphaZero loss): `alphazero_loss(...)` with cross-entropy on visits + MSE on terminal reward + L2; one-hot fallback for non-MCTS samples; `LossComponents` logged separately on `trainer.step`. Committed as `5423679`.
- 6-004b (MCTS CLI wiring): `data_collector_factory` slot on `TrainPolicy`, exclusivity invariant on `__post_init__`, lazy `MctsPolicy` import. 5 integration tests cover the factory resolver and exclusivity invariants.
- MCTS end-to-end smoke: `helperbot train --config configs/train.alphazero.smoke.yaml --seed 0` finished cleanly (1 game, 251 moves, ~1000 bridge snapshot/restore round-trips). Validates 6-004b against the real node bridge, not just stubs.
- 6-005 (eval-gated promotion): pure `should_promote(report, *, threshold, min_games)` + `PromotionDecision` dataclass; `eval_player_factory` + `eval_opponent` slots on `TrainPolicy`; end-of-training eval emits `eval.report` channel; CLI reads nested `eval:` block. 12 new tests (9 promotion unit + 3 eval-gate integration). Worker-reload-on-promotion semantics deferred to 6-006 since single-process trainer has no worker pool.

**Why it stopped here:** 6-005 done; 520 non-slow tests passing; ready for 6-006 (continuous interleaved loop).

## Autonomous session 2026-05-08 02:00–03:00 BRT (after user went to sleep)

What landed during this session:
- ADR-011 (continuous loop orchestration concretes) + amendment
- 6-006a (network distribution helper, 8/8 unit tests)
- 6-006b (worker entry point, 4/4 integration tests)
- 6-006 task spec rewritten to reference ADR-011
- Critical NaN regression in alphazero_loss caught + fixed (8f1e8ec) — would have silently broken every batched training run
- Reproducibility deck_pool bug also fixed in the same commit
- Slow reproducibility test re-validated end-to-end (147s, green)

Test counts moved from 520 → 533 passing (13 new tests), coverage stable around 89.5%.

The user should review:
1. **ADR-011** + its amendment — this is the design surface for 6-006c. The amendment in particular changes the queue payload shape from raw EpisodeStep to encoded samples.
2. **The 6-006c task** is the only remaining big code task in Phase 6. Per ADR-011 it's mechanical-ish; per the amendment it also needs a refactor of `_TrainingSample` from private to public + a small extension of 6-006b's `WorkerEpisode`. I deliberately did NOT implement 6-006c autonomously — the multiprocessing surface has too many subtle traps for unattended work.
3. **The NaN bug fix** at 8f1e8ec is non-optional; without it, every previous "training works" claim from this branch was in fact silently broken on any batch with variable action counts. The 6-004 / 6-005 / 6-004b commits are still architecturally correct, but the bug means they were never actually exercised against representative data until 8f1e8ec.

## Blockers

- **REQ-003 (live thecrucible.online deployment)** — needs coordination with keyteki maintainers via Discord `#development`. Captured as Phase 9 task `9-001`. Not blocking Phase 6.

## Recent Decisions

| Decision | Rationale | Date |
|---|---|---|
| ADR-010: search-state snapshot strategy revisited — true blob snapshot + batched MCTS | Action-replay restore + GPU-idle MCTS makes per-game wall time 20-30 min on RTX 3050; bulk self-play (6-006/6-007) is infeasible without throughput investment. Combined gain 15-65× per game; both techniques standard in the AlphaZero literature | 2026-05-06 |
| 6-002 acceptance amended — drop random-weight H2H strength claim; add wiring smoke | Random-weight 50-game H2H is statistically noisy and engine-bound (~3-4 hours on this hardware). Strength evidence belongs in 6-005 vs a trained baseline | 2026-05-06 |
| 6-001 — MCTS amortization strategy committed as `tree-reuse-with-cached-snapshots`; each child caches its snapshot blob the first time it is materialized | Restore cost is O(actions_from_root) per 6-000; caching child blobs at materialization keeps total restores ≤ N for N simulations (well below the ≤ 2N budget pinned by `test_expand_amortization.py`). The other amortization paths from 6-000 (NN-heavy/sim-light, batched evals) become tuning knobs rather than structural choices | 2026-05-06 |
| 6-000 — Path A committed via action-replay snapshot/restore RPC | True deep-clone of `Game` infeasible (`v8.serialize` rejects functions, no native deserialize). Action-replay satisfies the same RPC contract; byte-equivalence achieved by patching both `Math.random` and `crypto.randomUUID`. Cost is O(actions_from_root) — 6-001 must amortize | 2026-05-06 |
| ADR-009: search-time game model — perfect-info MCTS in self-play, determinized MCTS at play time, single `strength` runtime knob | Resolves the open question of how MCTS expands nodes when keyteki holds engine state in-process; encodes the cheating boundary architecturally; makes strength tiers a v1 product feature with no extra cost | 2026-05-06 |
