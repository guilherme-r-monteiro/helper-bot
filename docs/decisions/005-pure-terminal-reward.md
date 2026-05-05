# ADR 005: Pure terminal reward signal (+1 win / -1 loss); no intermediate shaping

**Status**: Accepted
**Date**: 2026-05-05
**Deciders**: Guilherme, AI pair-programming partner

## Context

The user is an experienced KeyForge player and offered to provide heuristics. A natural temptation is to shape the RL reward with intermediate signals — +ε for collecting amber, +ε for forging a key, -ε for losing a key creature, etc. — to speed credit assignment. But shaped rewards are well known to bias policies toward locally rewarding behaviors that don't correspond to winning. AlphaZero-lineage methods are explicitly designed around pure terminal rewards because they let the value network learn to estimate eventual outcome from any state — that's the whole point.

## Decision

The reward is +1 for the winning player and -1 for the losing player at game termination, broadcast back to every position in the episode. Zero intermediate rewards. Domain heuristics from the user feed into:
1. The hand-coded `HeuristicPolicy` baseline (REQ-005), used as a sparring partner and evaluation floor.
2. Optionally, MCTS rollout policies (a hybrid: the rollout falls back to a heuristic when the network is uncertain) — to be evaluated experimentally, but never as a reward modifier.

Domain heuristics never modify the training reward signal.

## Rationale

- Terminal-only rewards are what makes AlphaZero work. Shaping the reward defeats the value network's purpose.
- The temptation to "help the network learn faster" via shaping is well-documented as a pitfall in RL ("reward hacking" / "specification gaming").
- Heuristics are still valuable — just channeled into the right place (baseline opponent, optionally rollout fallback), not the reward.

## Consequences

### Positive
- The value network learns a true outcome predictor — usable in MCTS, in concede logic (REQ-020), and in a future "evaluation bar" (deferred feature).
- We avoid an entire class of training pathologies (policies that maximize amber-collection while losing).
- Heuristics still get used — just where they don't distort the signal.

### Negative
- **Slower credit assignment**: in long games, the network must propagate value through many decisions. Mitigations: AlphaZero's MCTS visits provide a strong supervised target; deeper search at training time helps.
- We won't see "the bot learns to collect amber first" early in training as a positive sign — early training will look noisy.

### Neutral
- The reward function is defined in `python/src/helperbot/domain/episode.py` as a single `terminal_reward()` method. Anyone tempted to add shaping must change the domain — making the decision visible.

## Alternatives Considered

| Alternative | Pros | Cons | Why Rejected |
|---|---|---|---|
| Aember-collection shaped reward | Faster early-training signal | Reward-hacking risk; biases policy toward greedy aember farming | Documented pitfall in card-game RL |
| Per-key-forge shaped reward (+0.33 per key) | Captures incremental progress | Same reward-hacking issue at smaller scale; biases away from long-horizon plays | Same reason |
| Reward = win + ε × (final amber margin) | Mild shaping; tie-breaker signal | Adds an arbitrary scalar; complicates reproducibility | Not worth the complexity |
| Inverse RL from heuristic-policy demonstrations | Learns from human-style play | Heavy machinery; constrains the bot to human-style play; not aligned with self-play goal | Out of scope; defeats the research-on-self-play angle |

## Implementation

- [ ] `python/src/helperbot/domain/episode.py` defines `terminal_reward(outcome: Outcome) -> Reward` — the only reward function in the codebase
- [ ] CI test: assert the reward function is pure and has no other call sites that mutate it
- [ ] HeuristicPolicy is a separate concrete `Policy` impl; it does not feed into the reward signal anywhere

## Success Metrics

- Self-play training, given enough episodes, produces a network that satisfies REQ-012 and REQ-013 strength targets.
- No PR ever introduces a reward-shaping term without first superseding this ADR.

## Review Date

Revisit only if v1 strength targets are not met after a documented training budget AND ablation shows shaping demonstrably helps without hacking. Even then, prefer increasing MCTS simulations or model size before reaching for shaping.
