# Decision Log: HelperBot

| ID | Title | Status | Date |
|---|---|---|---|
| [001](001-stdio-jsonl-ipc.md) | Stdio JSONL framing for Python↔Node IPC | Accepted | 2026-05-05 |
| [002](002-hexagonal-with-training-exception.md) | Hexagonal layering with one pragmatic exception for the training inner loop | Accepted | 2026-05-05 |
| [003](003-card-identity-encoding.md) | Card-identity encoding via embedding table with deterministic vocabulary | Accepted | 2026-05-05 |
| [004](004-continuous-interleaved-selfplay.md) | Continuous interleaved self-play and training (KataGo/Leela style) | Accepted | 2026-05-05 |
| [005](005-pure-terminal-reward.md) | Pure terminal reward signal (+1 win / -1 loss); no intermediate shaping | Accepted | 2026-05-05 |
| [006](006-node-subprocess-lifecycle.md) | Single persistent Node subprocess per worker, recycled every N games | Accepted | 2026-05-05 |
| [007](007-monorepo-structure.md) | Single repository monorepo (Python + Node + keyteki source) | Accepted | 2026-05-05 |
| [008](008-reproducibility-tolerance.md) | REQ-008 reproducibility tolerance band (≤ 2pp win-rate delta over 200 games) | Accepted | 2026-05-06 |
| [009](009-search-time-game-model.md) | Search-time game model — perfect-info self-play, determinized play-time, strength as a runtime knob | Accepted | 2026-05-06 |
| [010](010-search-state-snapshot-strategy.md) | Search-state snapshot strategy revisited — true blob snapshot + batched MCTS | Accepted | 2026-05-06 |
| [011](011-continuous-loop-orchestration.md) | Continuous interleaved loop — orchestration concretes (process model, replay buffer, eval cadence, shutdown) | Accepted | 2026-05-08 |
| [012](012-determinization-scrubber-permutation.md) | Determinization scrubber as pure permutation of existing card instances | Accepted | 2026-05-09 |
| [013](013-heuristic-teacher-warm-start.md) | Heuristic-teacher warm-start training mode (alongside pure self-play) | Accepted | 2026-05-10 |
