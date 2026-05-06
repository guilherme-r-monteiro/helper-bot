# HelperBot — Product Requirements Document

**Version:** 1.0
**Status:** In Review
**Audience:** Solo developer (Guilherme), AI pair-programming partner
**Generated:** 2026-05-05

> This document describes **what** the system must do, not **how** it must be built. Architectural and implementation decisions are made during the design session and recorded in `docs/architecture/` and `docs/decisions/`.

---

## 1. Context & Problem Statement

KeyForge is a unique-deck card game with a small but engaged player community that uses [thecrucible.online](https://thecrucible.online) (the open-source keyteki engine) as its primary online play venue. Because the active community is small, players who want to practice — testing a new deck, drilling sequencing on a known matchup, or simply learning the game — frequently cannot find an available opponent. There is no 24/7 training partner.

HelperBot is a machine-learning agent that plays KeyForge end-to-end through the keyteki engine. Its primary purpose is to give human players an always-available opponent for practice. Its secondary purpose is to serve as a structured research-and-learning project for the developer, exploring modern self-play reinforcement learning (AlphaZero-lineage) on a card game with a large stochastic action space.

---

## 2. Existing System

HelperBot does not stand alone — it plays through the existing keyteki engine. The local working copy of keyteki lives at `keyteki/` in this repository.

- **Input source:** The keyteki Node.js game engine (`keyteki/server/game/`) — produces game state, enumerates legal actions, applies actions, and emits events.
- **Processing unit:** A single KeyForge game instance: ordered turns, current player choice of house, sequence of legal actions until one player has forged three keys.
- **Adjacent systems that must not be broken:**
  - The keyteki engine source (we may *consume* it; we do not modify it).
  - The keyteki socket protocol used by thecrucible.online — HelperBot must speak this protocol cleanly when deployed live, exactly as a normal client would.
- **Constraints from the existing system:**
  - keyteki is JavaScript / Node.js. The bot's live-play inference path must be invocable from a Node process.
  - Card data lives in `keyteki/keyteki-json-data/packs/` as JSON files per set.
  - Game state and event shapes are defined by keyteki and not under our control.

The bot interfaces with keyteki through three distinct integration modes (REQ-001 / REQ-002 / REQ-003) that share a single logical port.

---

## 3. Scope

This system covers:

1. A reinforcement-learning agent that plays full KeyForge games end-to-end via keyteki, supporting all card sets keyteki implements.
2. A self-play training pipeline (AlphaZero-inspired: MCTS + learned policy/value network) that produces versioned, reproducible model checkpoints.
3. Three integration adapters for the same logical "play a game" port: headless in-process (training/benchmarks), local lobby (manual human testing), and live thecrucible.online (community deployment).
4. An evaluation harness that measures bot strength via automated win-rate matchups against fixed baselines.
5. A hand-coded heuristic baseline bot, used as both a sparring partner and a strength floor for evaluation.
6. A game replay / debug viewer that lets the developer inspect recorded games step-by-step.
7. A CI/CD pipeline (tests, lint, build) and an explicit phase-by-phase E2E plan with human-validation checkpoints.

This system does **not** cover:

- **Chat, emote, or social behaviors during live play** — the bot makes legal moves and concedes when applicable; no conversational output.
- **Deck building or deck selection logic** — a deck is supplied per game from outside the bot.
- **Computer-vision / OCR-based game-state ingestion** — the bot consumes structured engine state, never pixels.
- **Cross-game opponent modeling or metagame adaptation** — every game is played stateless w.r.t. prior opponents.
- **Distributed multi-machine training** — single-machine training only (RTX 3050 local, RTX 4000 Ada available for heavier runs).
- **A custom web UI / launcher** — live play uses keyteki's existing UI; everything else is CLI.
- **Public hosting infrastructure** — the live bot runs on the developer's own machine connecting outbound; no managed hosting, Kubernetes, or autoscaling.
- **Mobile or desktop applications.**
- **Comparing multiple RL algorithms head-to-head** — one approach is selected, refined, and shipped.
- **Publishing an academic paper** as a v1 deliverable.
- **Hyperparameter sweep infrastructure** (W&B sweeps, Optuna, etc.) — manual tuning with structured logging is sufficient for v1.

**Deferred to a later phase (documented, not built):**

- An "evaluation bar" / live win-probability indicator visualizing the bot's value-network output during a game (chess-engine-style).

---

## 4. Requirements

### REQ-001: Headless In-Process Engine Binding

The system shall provide a headless integration mode that imports and drives the keyteki game engine directly within the same process as the bot's training loop, with no network or socket layer in between.

**Acceptance:** A single CLI command runs N self-play games to completion using the headless adapter and writes structured per-game outcome records (winner, turn count, key forge events) without spawning any external server process.

---

### REQ-002: Local Lobby Integration

The system shall be capable of playing a complete KeyForge game against a human user on a locally-hosted keyteki instance, joining the lobby and acting via the same socket protocol a normal client uses.

**Acceptance:** A documented runbook brings up a local keyteki server (using its existing Docker compose) and starts the bot; a human can then join the lobby, start a game against the bot, and play through to a forged-three-keys outcome.

---

### REQ-003: Live thecrucible.online Deployment

The system shall be capable of connecting outbound to the public thecrucible.online server as a normal client and playing complete games against real human users, contingent on prior coordination with the keyteki maintainers.

**Acceptance:** The bot connects to thecrucible.online with credentials, accepts a game invitation (or hosts one), plays through to game end without disconnection-due-to-bot-fault, and the session is logged.

---

### REQ-004: AlphaZero-Inspired Self-Play Learning

The bot's primary decision-making policy shall be trained via self-play reinforcement learning using a learned policy/value neural network paired with a Monte Carlo Tree Search lookahead, in the AlphaZero lineage. Self-play search may use perfect information (we own both seats); play-time search must operate over determinizations of hidden information only — see ADR-009 for the search-time game model.

**Acceptance:** A trained checkpoint exists whose policy is invoked by an MCTS rollout at decision time; ablation runs (network only / MCTS only / both) are runnable from the CLI and produce comparable win-rate logs; a non-cheating audit test asserts the play-time `MctsPolicy` reads no opponent-hidden fields from its observations (per ADR-009).

---

### REQ-005: Heuristic Baseline Opponent

The system shall include a deterministic, hand-coded heuristic bot (no learned components) that plays legal KeyForge games end-to-end and serves as the strength floor for evaluation.

**Acceptance:** The heuristic bot completes 100 self-vs-self games with zero illegal-action errors and beats a uniform-random-action opponent in at least 95 of 100 games.

---

### REQ-006: Bring-Your-Own-Deck Game Setup

The bot shall accept a KeyForge deck (in keyteki's existing deck format) per game, and shall not perform any deck construction or deck selection of its own.

**Acceptance:** A CLI invocation that supplies a specific deck identifier produces a game in which the bot uses exactly that deck; supplying an invalid deck identifier produces a clear validation error and no game is started.

---

### REQ-007: Full keyteki Card Pool Support

The bot shall handle every card and every set that the keyteki engine supports at the time of training, including variants the engine treats as distinct cards (Anomalies, Evil Twin, House-shifted, Mavericks).

**Acceptance:** A coverage check enumerates all card identifiers present in `keyteki/keyteki-json-data/packs/` and confirms the bot's observation encoder produces a defined embedding for each one (no unknown-card fallthrough).

---

### REQ-008: Reproducible Training Runs

Every training run shall be reproducible from a committed configuration file plus a recorded random seed: rerunning the same config and seed on the same code revision produces results that match within a documented tolerance.

**Acceptance:** Two independent runs of the same `train.yaml` and `--seed N` on the same git revision produce model checkpoints whose evaluation win-rate against the heuristic baseline differs by no more than a documented threshold (e.g. ±2 percentage points over 200 evaluation games).

---

### REQ-009: Versioned Training Pipeline

The training pipeline (configs, code revision, checkpoints, logs, replay buffer summaries, evaluation reports) shall be the central versioned artifact of the project, structured so that any past run can be located, inspected, and re-executed.

**Acceptance:** Each training run is recorded with: a unique run ID, the git commit hash, the resolved config, the seed, all checkpoints, training metrics over time, and a final evaluation report — all under a deterministic directory layout.

---

### REQ-010: Automated Evaluation Harness

The system shall provide an evaluation harness that runs configurable bot-vs-bot matchups (any two of: random, heuristic, model checkpoint A, model checkpoint B) and reports win rate with confidence intervals.

**Acceptance:** A single CLI command `evaluate --player-a <id> --player-b <id> --games N` produces a report containing win rate, 95% confidence interval, average game length, and the win-rate breakdown over the first/second player.

---

### REQ-011: Game Replay & Debug Viewer

The system shall record every game it plays in a replay format and provide a tool to step through any recorded game action-by-action, showing the game state and (for model-driven games) the policy distribution and value estimate at each decision point.

**Acceptance:** Selecting any recorded game by ID via a CLI command opens a replay session that lets the user step forward and backward through actions, with each step printing the current game state plus model outputs when applicable.

---

### REQ-012: Strength Targets — Random Opponent

A v1 release-candidate model shall beat a uniform-random-action opponent in at least 95% of games over a 200-game evaluation, on decks drawn from a documented evaluation deck pool.

**Acceptance:** `evaluate --player-a release-candidate --player-b random --games 200` reports a win rate ≥ 95%.

---

### REQ-013: Strength Targets — Heuristic Opponent

A v1 release-candidate model shall beat the hand-coded heuristic bot (REQ-005) in at least 60% of games over a 200-game evaluation, on the same deck pool.

**Acceptance:** `evaluate --player-a release-candidate --player-b heuristic --games 200` reports a win rate ≥ 60% with a 95% confidence interval whose lower bound is ≥ 55%.

---

### REQ-014: Game Completion Reliability

The bot shall play games to a legal end state (one player forges a third key, or a player concedes) without internal error in at least 99% of attempted games during evaluation.

**Acceptance:** Across the most recent 1000 games logged in any integration mode, fewer than 10 are recorded with a `bot-internal-error` or `illegal-action` outcome.

---

### REQ-015: Hexagonal / DDD Architecture

The codebase shall be organized into a domain layer (game state abstractions, action types, reward function, policy interface), an application layer (use cases such as `RunSelfPlayEpisode`, `TrainPolicy`, `EvaluateBot`, `PlayLiveGame`), and an infrastructure layer (engine adapters, model adapters, persistence, CLI), with dependency direction strictly inward.

**Acceptance:** A static dependency check in CI fails if the domain layer imports from the infrastructure or application layers, or if the application layer imports from the infrastructure layer.

---

### REQ-016: CI/CD Pipeline From Day One

Every commit on a feature branch shall trigger an automated pipeline running unit tests, integration tests, type checks, and linters before merge is permitted.

**Acceptance:** A protected `main` branch rule (or equivalent local pre-merge gate while the repo is local-only) blocks merging any branch whose latest pipeline run did not pass; the pipeline configuration is committed in the repository.

---

### REQ-017: E2E Phase Plan With Human-Validation Checkpoints

Project execution shall follow an explicit phased plan; each phase has an end-to-end demo that the human developer must sign off on before the next phase begins.

**Acceptance:** `docs/tasks/` contains phase-grouped task files; each phase has at minimum one task whose verification step is "human runs the demo and confirms acceptance"; the project status file (`docs/status.md`) tracks the current phase.

---

### REQ-018: Test Coverage Floor

All code in the domain and application layers shall be covered by automated tests at a level no lower than the project-wide coverage threshold defined in CI.

**Acceptance:** The CI pipeline reports test coverage and fails the build if domain-layer or application-layer coverage drops below the documented threshold (e.g. 80%).

---

### REQ-019: Cross-Language Inference Boundary

Models trained in Python (PyTorch) shall be exportable to a format that can be loaded and executed inside a Node.js process colocated with keyteki, so that live and local-lobby play do not require a Python process at decision time.

**Acceptance:** A trained PyTorch checkpoint is exported (e.g. via ONNX) and the live-play adapter loads it in Node and produces the same action distribution as the Python implementation for a fixed test game state, within numerical tolerance.

---

### REQ-020: Concede Behavior

When the bot's value estimate of the current position falls below a configurable concede threshold and remains below it for a configurable number of plies, the bot shall concede the game cleanly through the engine's surrender action.

**Acceptance:** A unit test constructs a game state with a value estimate below the threshold for the required ply count and asserts that the bot's chosen action is the concede action.

---

### REQ-021: Strength Configuration

The bot shall expose a single user-facing `strength` parameter that selects a play tier covering opponents from "first ever game" to "experienced regular." The mapping from `strength` to internal knobs (policy class, MCTS simulation count, action-selection temperature, ε-noise) shall be a documented configuration, uniform across local-lobby and live integration modes; only the per-move time budget may differ between modes. The supported tiers are at minimum: `random`, `beginner`, `casual`, `intermediate`, `strong`, `expert`, `max`. See ADR-009.

**Acceptance:** A CLI flag `--strength <tier>` is accepted in evaluate, local-lobby, and live commands; an integration test plays a fixed-deck round-robin among the seven tiers and asserts each adjacent pair of tiers shows a separation of ≥ 60% win rate over 200 games (higher tier wins). A unit test asserts the strength-to-knobs mapping is the same value object used by every command.

---

## 5. Outputs

### 5.1 Trained Model Checkpoints

- **Format:** PyTorch `.pt` for training; ONNX `.onnx` for live inference.
- **Where:** `runs/<run-id>/checkpoints/<step>.pt` and a paired `<step>.onnx` for designated release-candidate steps.
- **Trigger:** Written every N training steps and at end of training.

### 5.2 Training Run Records

- **Format:** Per-run directory containing the resolved config (`config.yaml`), git commit hash file, seed file, training metrics in a structured format (CSV/JSONL), and a final summary JSON.
- **Where:** `runs/<run-id>/`.
- **Trigger:** Created on every training run start.

### 5.3 Evaluation Reports

- **Format:** Markdown report + JSON dump with win rate, confidence interval, average game length, and matchup metadata.
- **Where:** `evaluations/<eval-id>/report.md` and `report.json`.
- **Trigger:** Created on every `evaluate` CLI run.

### 5.4 Game Replays

- **Format:** Structured, deterministic replay file (JSONL of action records) per game, sufficient to reconstruct the full game state via the keyteki engine.
- **Where:** `replays/<game-id>.jsonl`.
- **Trigger:** Written by every game in any integration mode.

### 5.5 ONNX Inference Bundle (live deployment artifact)

- **Format:** A directory containing the ONNX model, tokenizer/encoder metadata, and a manifest.
- **Where:** `releases/<version>/`.
- **Trigger:** Cut from a designated release-candidate checkpoint.

---

## 6. Configuration

| Parameter | Description | Type | Constraint |
|-----------|-------------|------|------------|
| `seed` | Master random seed for the run | integer | ≥ 0 |
| `mode` | Integration mode | enum | `headless` \| `local-lobby` \| `live` |
| `card-sets` | KeyForge sets enabled for this run | list of strings | non-empty; each entry must match a set in `keyteki-json-data/packs/` |
| `deck-pool` | Path to a list of deck identifiers used in self-play and evaluation | string (path) | file must exist |
| `mcts.simulations` | MCTS simulations per move | integer | ≥ 1 |
| `mcts.c-puct` | MCTS exploration constant | float | > 0 |
| `train.batch-size` | Training batch size | integer | ≥ 1 |
| `train.learning-rate` | Optimizer learning rate | float | > 0 |
| `train.checkpoint-every` | Steps between checkpoints | integer | ≥ 1 |
| `eval.opponent` | Opponent for periodic eval during training | enum | `random` \| `heuristic` \| `prev-checkpoint` |
| `eval.games` | Games per evaluation pass | integer | ≥ 1 |
| `concede.value-threshold` | Value estimate below which the bot considers conceding | float | in [-1, 0] |
| `concede.persistence-plies` | Plies the value must remain below threshold to concede | integer | ≥ 1 |

---

## 7. Data Quality & Error Handling

- **Engine raises an unexpected error mid-game** — the game is aborted, the partial replay is persisted, the run records the failure with the engine error, and training/evaluation continues with the next game.
- **The model proposes an action that the engine rejects as illegal** — treated as a bug; the game is aborted, the offending state and action are dumped to a `bug-reports/` directory, and the run halts (illegal-action incidents are alarms, not warnings).
- **Live socket disconnection mid-game** — the bot attempts a bounded number of reconnects (configurable); on giving up, the game is recorded as `bot-disconnected` and the bot returns to lobby idle.
- **Deck identifier not found** — game start fails with a clear validation error; no partial game is created.
- **GPU/CUDA unavailable when expected** — training fails fast with a clear message rather than silently falling back to CPU.
- **Disk full while writing checkpoints / replays** — the writer retries once with backoff, then raises; no partial / truncated checkpoint files are left behind.

---

## 8. Known Limitations

- **Single-machine training budget.** Self-play episodes are gated by RTX 3050 / RTX 4000 Ada throughput. Strength targets (REQ-012, REQ-013) are calibrated to this budget; an "expert-level" bot is not promised by v1.
- **No metagame / opponent modeling.** Each game is played independently; the bot does not adapt across games to a specific opponent's style.
- **Card-pool freeze per training run.** A model is trained against the card pool snapshot at run start. Newly-released keyteki sets require a new training run; on-the-fly card additions are not supported.
- **Live play depends on outbound connectivity from the developer's machine.** There is no managed deployment; if the host machine is offline, the live bot is offline.
- **Replay format is engine-coupled.** Replays depend on keyteki's state shape; a breaking change in keyteki may invalidate older replays.
- **Coordination with keyteki maintainers gates REQ-003.** Live deployment will not begin until that coordination is complete.

---

## 9. Interfaces

### 9.1 CLI (primary)

A single root command exposes subcommands for every developer-facing operation:

- `helperbot train --config <path> --seed <int>` — runs a self-play training pipeline.
- `helperbot evaluate --player-a <id> --player-b <id> --games <int>` — runs an evaluation matchup.
- `helperbot play headless --player-a <id> --player-b <id> --deck-a <id> --deck-b <id>` — plays one or more headless games.
- `helperbot play local-lobby --bot <id> --deck <id>` — connects the bot to a local keyteki lobby.
- `helperbot play live --bot <id> --deck <id> --credentials <path>` — connects the bot to thecrucible.online.
- `helperbot replay <game-id>` — opens a game replay viewer.
- `helperbot export --checkpoint <path> --format onnx --out <path>` — exports a trained model for inference.

### 9.2 keyteki Socket Protocol Adapter

For local-lobby and live modes, the bot speaks keyteki's existing client socket protocol. The bot does not define a new protocol; it conforms to keyteki's.

### 9.3 In-Process Engine Adapter

For headless mode, the bot consumes keyteki via a Node-side adapter that exposes a stable port to the rest of the system: enumerate legal actions for a state, apply an action, observe the next state, observe terminal state and outcome.

---

## 10. Constraints & Non-Requirements

**Hard constraints (must be respected):**

- License is **MIT**.
- Bot training implementation is **Python with PyTorch**.
- Live and local-lobby inference run **in Node.js** alongside keyteki — Python is not in the live-play hot path.
- Code organization follows **hexagonal / DDD layering** (domain → application → infrastructure).
- All work is **versioned in git** from project start; remote push happens later in the timeline.
- A **CI pipeline** with tests, linting, and type checks gates merges from day one.
- Project is developed by **a single developer** (with AI pair programming); no multi-developer coordination concerns.
- Every phase ends with an **end-to-end demo signed off by the developer** before the next phase starts.
- **Reproducibility:** every published result must be reproducible from a committed config + seed + git revision.

**Explicitly out of scope for this version:**

- Chat or social behaviors during live play.
- Deck building or deck selection by the bot.
- Computer-vision / OCR-based state ingestion.
- Cross-game opponent modeling.
- Distributed multi-machine training.
- Custom web UI, mobile apps, desktop apps.
- Public hosting infrastructure (Kubernetes, autoscaling).
- Comparing multiple RL algorithm families head-to-head.
- Publishing an academic paper as a v1 deliverable.
- Hyperparameter sweep infrastructure.

**Non-requirements (intentional non-goals — these may be common asks but are not promised):**

- "Beats expert humans" — not a v1 target. Strength is bounded by REQ-012 and REQ-013.
- "Fast inference" — no specific latency SLA other than "playable at human pace in live mode" (an architecture-phase decision, not a PRD requirement).
- "Generalizes to new card sets without retraining" — not promised; new sets require a new training run.
- "Explains its moves" — natural-language commentary is deferred (see Section 3, deferred items).

---

## Appendix A — Architecture Guidance

Two architectural notes worth recording before the architect picks a design:

1. **The integration boundary is the strongest port.** "Play a game" has three concrete adapters (headless in-process, local-lobby socket, live thecrucible.online socket) of one logical port. This is the place where hexagonal architecture earns its keep — the application-layer use cases (`RunSelfPlayEpisode`, `PlayLiveGame`) should be identical across adapters.

2. **The training inner loop is not a hexagonal-architecture client.** Hot-path tensor operations and PyTorch model code should not be wrapped in port interfaces — that's ceremony for ceremony's sake. Treat "the trainer" as a single application-layer use case whose internals are pragmatic PyTorch code, with ports only at the boundaries that genuinely cross to external systems (engine, persistence, metrics).
