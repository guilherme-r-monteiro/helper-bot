# ADR 013: Heuristic-teacher warm-start training mode

**Status**: Accepted
**Date**: 2026-05-10
**Deciders**: Guilherme Monteiro

## Context

REQ-004 mandates AlphaZero-style self-play with MCTS lookahead as the
*primary* learning mechanism. The original 6-007 1-hour stability soak
followed REQ-004 literally: two copies of the same (randomly initialised)
`MctsPolicy` play both seats of every self-play game.

After landing 6-002b (closure-barrier fix) and 6-002d (handle-mode IPC,
~3× faster MCTS expand), the soak now runs cleanly with no errors and
healthy IPC throughput. But it still produces **zero completed
episodes in an hour** on gpu-host. Diagnosis:

- A randomly-initialised network produces essentially random move
  selection at the leaves of every MCTS rollout.
- Two random players on a KeyForge board reach near-deterministic
  stalemates — neither side accumulates enough Æmber to forge a key.
- The `_play_episode` loop caps at `max_steps=5000`, so each episode
  takes the entire wall-time budget of the cap before terminating, with
  no winner.
- At observed throughput (~1 move/sec/worker after IPC fix) one episode
  takes ~83 minutes — slower than the entire soak.

For comparison, the existing `HeuristicPolicy` (REQ-005) finishes a
heuristic-vs-random game in **193.7 moves on average** (200/200 wins;
see `evaluations/req-005-heuristic-vs-random/report.md`). A heuristic
opponent terminates games naturally because it actually knows how to
forge keys.

The 6-007 acceptance bar (≥ 100 completed episodes in a 1-hour soak) is
therefore not reachable from a random init under pure self-play, no
matter how fast the IPC gets. The problem is the *training methodology*
during cold-start, not throughput.

## Decision

Introduce a **heuristic-teacher warm-start mode** as an alternative
self-play methodology, opt-in via training config:

- New config knob `self_play_opponent: self | heuristic`. Default
  remains `self` (no behaviour change for existing runs).
- When `self_play_opponent: heuristic`, each self-play episode is played
  by:
  - **Network side**: the current `MctsPolicy` instance (the policy
    we are training), with MCTS lookahead as before.
  - **Opponent side**: a fresh `HeuristicPolicy` instance — fixed,
    deterministic, no learning, no MCTS.
- The network alternates seats game-to-game (worker tracks parity) so
  the bot does not overfit to a specific player slot.
- `_PendingSample` is emitted **only** for moves where the network
  was the active player. Heuristic-side moves are not training data;
  the loss function never sees them.
- Terminal reward is still pure win/loss (ADR-005): +1 for the
  network's seat winning, -1 for losing, 0 for a step-cap draw.
- All other AlphaZero machinery (MCTS, network architecture, replay
  buffer, periodic checkpoint, eval cadence, promotion gates) is
  unchanged.

This is a *bootstrap* mechanism, not a replacement for true self-play.
Once the network beats the heuristic consistently (eval win-rate against
the heuristic > 70% for N consecutive evals, threshold TBD by 6-010
follow-up), training should transition back to `self_play_opponent:
self` for the long tail of optimisation. That transition is out of
scope for the initial implementation; for now the operator switches the
config manually.

## Rationale

1. **Unlocks the 6-007 acceptance bar.** Mixed-policy episodes
   terminate in ~200 moves instead of capping at 5000. At measured
   throughput, that's ~3 minutes per episode → ~80 episodes per worker
   per hour → ~320 total with 4 workers — comfortably above the
   ≥ 100 bar.

2. **Faithful to REQ-004's intent.** REQ-004 mandates that the bot's
   "primary decision-making policy shall be trained via self-play RL".
   The trained policy is still a network + MCTS lookahead trained
   against a non-cheating opponent. The acceptance criterion is on the
   *trained checkpoint's behaviour*, not on the training schedule.
   Warm-start with a teacher is a standard bootstrap (DAgger / expert
   iteration / RL-from-demonstrations) and does not violate the spirit
   of REQ-004.

3. **Provides a real learning signal from move 1.** With random
   self-play, the network gets ~5000 garbage-correlated states per
   episode and a single terminal reward of 0 (step-cap draw). With
   heuristic-teacher, the network gets ~200 states per episode and a
   *meaningful* terminal reward driven by the heuristic's competent
   play. Gradient steps actually correlate with winning behaviour.

4. **No new dependencies.** `HeuristicPolicy` already exists, is
   evaluated against random in `evaluations/req-005-heuristic-vs-random`,
   and is already wired as `eval_opponent` via `_resolve_eval_setup`
   in `train_cmd.py`. The same factory is reused for self-play.

5. **Reversible.** The config knob defaults to the original behaviour.
   Pure-self-play runs are unchanged. A future run can switch back at
   any commit.

## Consequences

### Positive

- 6-007 acceptance bar becomes reachable without arbitrarily lowering
  `max_steps` or shrinking simulation counts.
- Network learns from competent positions early in training, which
  should dramatically reduce the time-to-first-promotion event.
- 6-009d's 50-game heuristic-strength test becomes a natural progress
  signal during training, not just a final acceptance check.

### Negative

- Risk of **mode collapse onto the heuristic's playstyle**. If we
  never transition to self-play, the trained network may plateau at
  "slightly better than the heuristic" without discovering novel
  strategies the heuristic doesn't encode. Mitigation: monitor
  eval win-rate vs. heuristic; once it stabilises high, switch to
  `self_play_opponent: self`.
- Asymmetric training data: only ~half of each game's moves become
  training samples. Effective sample rate drops, but is more than
  compensated for by faster episode completion.
- Operator burden: the methodology transition (heuristic → self) is
  manual. A future task could automate it based on eval gates.

### Neutral

- The eval system is unchanged; the trained network is still scored
  against the heuristic (eval opponent) and against past champions of
  itself (promotion gate). The bar in eval remains.
- `_play_episode`'s sample collection logic gains a "training side"
  flag but otherwise unchanged.
- Worker spawns one extra small `HeuristicPolicy` instance per game.
  Memory and CPU overhead are negligible.

## Alternatives Considered

| Alternative | Pros | Cons | Why Rejected |
|---|---|---|---|
| Lower `max_steps` to ~300 | Tiny change, no new code | Truncates 95% of moves; produces ~24 samples/episode of *near-random* play; terminal reward is meaningless because the cap was hit. Trains the net to lose, not to win. | Doesn't actually generate a useful learning signal. |
| Skip warm-start; expand soak to many hours | Pure REQ-004 reading | Each episode still takes 83 min on gpu-host; even a 24-hour soak gives ~17 episodes per worker. Compute-inefficient and still won't clear bar in the time scale we care about. | Multi-day compute for a problem solvable with ~150 LOC. |
| Use a smaller network so forward pass is faster | Cheap forward pass | Forward pass is ~5% of move cost (see 6-002d profile); not the bottleneck. Smaller net learns worse. | Wrong lever. |
| Pretrain on heuristic games offline (supervised) | Standard imitation learning | Adds an offline pipeline; loses the online MCTS visit-distribution signal during pretrain; changes the architecture more than necessary. | More invasive than online warm-start; can revisit if heuristic-teacher plateaus. |

## Implementation

Tracked in `docs/tasks/backlog/6-010-heuristic-teacher-training-mode.md`.

- [ ] `_worker.py`: accept `opponent_policy_factory` arg; instantiate
      both policies; alternate seats; dispatch in `_play_episode` by
      active player; gate `_PendingSample` emission on
      `active_player == training_side`.
- [ ] `train_cmd.py`: parse `self_play_opponent` from config; resolve
      to a policy factory (`None` for self-mode, `HeuristicPolicy`
      factory for heuristic-mode); thread through to workers.
- [ ] `train.alphazero.1h-stability.yaml`: add `self_play_opponent:
      heuristic` for the 6-007 retry config.
- [ ] Unit test: mixed-mode `_play_episode` emits samples only for
      `training_side` moves; seat alternation across games.
- [ ] Integration test: short heuristic-teacher run terminates within
      300 moves on the deck-a/deck-b fixtures with no
      `worker.error` events.

## Success Metrics

- 6-007 1-hour soak with `self_play_opponent: heuristic` emits
  ≥ 100 `worker.episode_completed` events, ≥ 1 `network.promoted`
  event, zero `worker.error` events.
- After 6-010 lands, 6-009d's 50-game strength test shows non-zero
  network win-rate against the heuristic within the first 1-hour soak
  (current cold-start: 0 wins because no episodes complete).

## Review Date

Revisit when the trained network reaches > 70% eval win-rate against the
heuristic for 3 consecutive eval cycles, or after the first 24-hour
training run, whichever comes first. At that point evaluate whether to
auto-transition to pure self-play.
