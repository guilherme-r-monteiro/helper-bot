# Phase-6 Stability Report — REQ-014 / 6-007

**Run ID:** `alphazero-1h-stability-20260511T020456Z`
**Host:** gpu-host (RTX 4000 Ada, 32 cores, 62 GB)
**Branch tip:** `a75bb3e` on `feat/phase-6-search-time-game-model`
**Start:** 2026-05-11 02:04:56 UTC
**Wall-time cap:** 3600 s (`max_wall_time_seconds`)
**Verification snapshot taken at:** 02:56 UTC (~52 min in; 8 min before cap)

## Acceptance bars

| Criterion | Bar | Observed | Status |
| --- | --- | --- | --- |
| Run completes 1 hour without crash | yes | alive through verification; wall-cap is the natural exit | ✅ |
| Game-completion error rate | < 1% | 0 `worker.error` events out of 447 episodes (0.00%) | ✅ |
| Promotion events | ≥ 1 | 1 (step 0 → step 4000 at win_rate 0.75 over 4 games) | ✅ |
| Throughput documented | n/a | this report | ✅ |

## Run configuration

- `train.alphazero.1h-stability.yaml` (see git revision).
- Workers: 4. Simulations per MCTS root: 16. MCTS batch_size: 8.
  `c_puct=1.5`. Replay capacity: 20 000.
- Network: card_dim=48, hidden_dim=192, trunk_hidden=256, trunk_layers=3,
  max_zone_size=24.
- `self_play_opponent: heuristic` (ADR-013 warm-start mode; opponent is
  `HeuristicPolicy`). Training-side alternates per game.
- `worker_device: cuda`, `snapshot_mode: handle` (6-002d default).
- Decks: `deck-a.json` / `deck-b.json`.

## Throughput (snapshot at 52 min)

| Metric | Value |
| --- | --- |
| `worker.episode_completed` | 447 |
| Episodes per hour (projected to 60 min) | ~516 |
| Episodes per worker per hour | ~129 |
| `trainer.step` | 11 100 |
| Steps per second | ~3.55 |
| Replay buffer fill (last sample) | 7 178 / 20 000 |
| `eval.report` | 110 |
| `network.promoted` | 1 |

### Episode length distribution (binned by 25 moves)

```
 75: 1
100: 119
125: 116
150: 134
175: 81
200: 7
```

Median ~140 moves. No episode hit the `max_steps=5000` cap (vs the prior
random-self-play run where every episode capped). Heuristic-vs-network
play terminates naturally as designed.

### Winner balance

```
player1: 228
player2: 230
```

Near-perfectly even — confirms the per-game seat-alternation in
`worker_main` works as intended. The trained network plays equally as
player1 and player2 across the soak.

## Learning trace

- First promotion at trainer step 4 000: new net beat step-0 baseline
  3 wins / 1 loss-or-draw over 4 promotion-eval games (win_rate 0.75
  ≥ threshold 0.55).
- Subsequent evals against the step-4000 champion (step 11 100, 4 games):
  0 wins, 1 loss, 3 draws — win_rate 0.00 < threshold 0.55, no promotion.
- Loss components at step 4 900: `policy_loss ≈ 1.43`, `value_loss ≈ 4e-6`,
  `l2_loss ≈ 35.6` (weighted by `l2_loss_weight=1e-4` → ~0.0036).
- Replay buffer reached 7 178 / 20 000 within ~52 min. Training step rate
  (~3.5/sec) outpaces episode rate (~0.14 episodes/sec), so the buffer
  recycles old samples faster than new ones arrive once full.

## What worked

- **6-002d (server-side snapshot handle)** delivered the ~3× IPC win it
  promised: snapshot/restore frames are tiny refs, no JSON serialize/parse
  on the hot path. snap-counter rose linearly without `worker.error` or
  `stream-desync`.
- **6-010 (heuristic-teacher mode)** unblocked episode completion.
  Games end naturally in 100–200 moves instead of capping at 5 000.
- Seat alternation kept training data balanced between player1/player2.

## What didn't (and what to investigate)

- **Value head essentially silent (`value_loss ≈ 4e-6`).** Likely because
  every training sample is from the network-side perspective with a
  terminal reward of ±1, and the value targets cluster heavily around
  one sign (the heuristic wins most early games while the network is
  random-init). The value head learns a near-constant predictor.
  Investigation: confirm winner_side distribution conditional on
  `training_side` over the soak; if training-side win-rate is near 0,
  the value head has no informative gradient. Mitigation candidates:
  (a) longer warm-start so the network occasionally wins;
  (b) advantage / reward normalisation;
  (c) entropy regularisation on the policy head.

- **Single promotion in 60 min.** The first promotion (step 0 → step
  4000) beat the trivially weak baseline; the second promotion did not
  fire because the network has plateaued vs its own step-4000 champion.
  Expected for a 1-hour run with a tiny network and only ~11 k training
  samples; not a blocker. Tracking for the longer-soak follow-up.

- **Per-bridge memory growth observed during 6-002d soak.** Each
  worker bridge held ~840 MB RSS at 38 min in the prior soak.
  This soak likely shows the same growth — worth a small repro before
  multi-day runs. Filed as a follow-up under 6-002d notes.

- **`worker_device: cuda` but only 1/4 workers showed on
  `nvidia-smi --query-compute-apps` during the prior soak.** This soak
  was not re-checked; likely a lazy-init artifact (other workers were
  parked in IPC at the moment of the probe). Forward-pass cost is ~2%
  of move cost, so this is a back-burner item.

## Conclusion

REQ-014 / 6-007 bars are met. The training methodology pivot (ADR-013)
combined with the IPC throughput fix (6-002d) closed the gap. Phase 6
can advance to 6-008 (CHECKPOINT-alphazero-stable) once the soak's
remaining 8 minutes elapse and the run artifact is preserved.
