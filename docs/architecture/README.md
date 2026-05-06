# Architecture: HelperBot

> **Generated:** 2026-05-05
> **Last revised:** 2026-05-06 (ADR-009 — search-time game model + strength configuration)
> **Method:** Sequential Thinking MCP (10 thoughts; design grounded in direct inspection of `keyteki/server/game/game.js`, `keyteki/test/helpers/gameflowwrapper.js`, `keyteki/server/lobby.js`).
> **PRD Version:** 1.0 (`docs/prd/full-prd.md`)
> **Revise when:** PRD requirements change, layer boundaries are crossed, a new integration mode is added, or any ADR in `docs/decisions/` is superseded.

---

## System Overview

HelperBot is a self-play-trained KeyForge bot that plays the game through the keyteki engine. The system has three integration modes (headless, local-lobby, live thecrucible.online) that share one logical "play a game" port. Training happens in Python (PyTorch); live and local-lobby inference run in Node.js (ONNX Runtime) alongside keyteki to keep Python out of the live-play hot path. The codebase is a monorepo with `python/`, `node/`, and the existing `keyteki/` working copy at root.

---

## Architecture Pattern

**Selected Pattern:** Hexagonal (Ports & Adapters) with one pragmatic exception for the training inner loop.

**Rationale:** REQ-001, REQ-002, and REQ-003 are three concrete adapters of one logical port — this is the textbook case where hexagonal architecture earns its keep. The application layer (`RunSelfPlayEpisode`, `PlayLiveGame`, etc.) must be identical across all three adapters; if they coupled to keyteki internals or socket transport, the live-play story would not work. The pragmatic exception: PyTorch tensor ops in `TrainPolicy.execute` are not wrapped in port interfaces. Wrapping them would be ceremony for ceremony's sake. Ports exist only at boundary crossings (engine, replay store, checkpoint store, metrics sink).

---

## Requirement-to-Component Map

| PRD Requirement | Component | Layer | Responsibility |
|---|---|---|---|
| REQ-001: Headless engine binding | `HeadlessEngineAdapter` (Py) + `engine-bridge.js` (Node) | Infrastructure | Spawns Node subprocess, drives keyteki Game directly via `gameflowwrapper`-style construction |
| REQ-002: Local lobby integration | `LocalLobbyEngineAdapter` (Py) + `local-lobby-bridge.js` (Node) | Infrastructure | Same JSONL protocol, socket.io client to local keyteki |
| REQ-003: Live thecrucible.online | `LiveEngineAdapter` (Py) + `live-bridge.js` (Node) | Infrastructure | Same as local-lobby with public URL + credentials |
| REQ-004: AlphaZero self-play RL | `MctsPolicy` + `NeuralPolicy` + `TrainPolicy` use case | Infrastructure (policies), Application (use case) | PUCT MCTS lookahead with learned policy/value priors; perfect-info during training, determinized at play time (ADR-009) |
| REQ-005: Heuristic baseline | `HeuristicPolicy` | Infrastructure | Hand-coded rule-based policy |
| REQ-006: Bring-your-own deck | `DeckId` value object + CLI argument | Domain (type) + Infrastructure (CLI) | Deck flows through the system unmodified |
| REQ-007: Full card-pool support | `EncodingSchema` + `state-encoder.json` artifact | Domain | Vocabulary + feature layout; OOV = hard error |
| REQ-008: Reproducible training | `seed_everything()` recipe + `IRunRecorder` | Application + Infrastructure | Seeds + git commit + config baked into every run |
| REQ-009: Versioned training pipeline | `IRunRecorder` + `runs/<run-id>/` layout | Infrastructure | Deterministic per-run directory, all artifacts captured |
| REQ-010: Evaluation harness | `EvaluateBot` use case + CLI | Application + Infrastructure | N-game matchups with win-rate + 95% CI |
| REQ-011: Replay viewer | `IReplayStore` + `ReplayGame` use case + CLI | Application + Infrastructure | JSONL replays + step-through tool |
| REQ-012: ≥95% vs random | Acceptance evaluation in `evaluations/release-candidate/` | (verification artifact) | — |
| REQ-013: ≥60% vs heuristic | Acceptance evaluation | (verification artifact) | — |
| REQ-014: ≥99% game completion | Engine adapter error-handling contract | Infrastructure | Subprocess recycling, error capture, structured outcomes |
| REQ-015: Hexagonal/DDD | Layer dependency rules + CI dependency check | (cross-cutting) | `import-linter` enforces layer rules |
| REQ-016: CI/CD from day one | `.github/workflows/ci.yml` | (cross-cutting) | ruff, mypy, pytest, vitest, coverage gate |
| REQ-017: Phased E2E plan | `docs/tasks/` phase grouping | (process) | Per-phase human-validation checkpoint task |
| REQ-018: Coverage floor | `pytest --cov-fail-under=80` in CI | (cross-cutting) | Build fails below threshold |
| REQ-019: Cross-language inference | `ExportInferenceBundle` use case + `onnx-policy.js` + `state-encoder.json` | Application (Py) + Infrastructure (Node) | PyTorch → ONNX → onnxruntime-node, schema crosses as JSON |
| REQ-020: Concede behavior | `Policy.select_action` decision branch keyed on value-threshold + persistence | Domain (rule) + Infrastructure (policy impl) | Threshold + ply count both configurable |
| REQ-021: Strength configuration | `StrengthConfig` value object + CLI/config surface + per-strength `Policy` factory | Domain (config), Application (factory), Infrastructure (CLI) | Single `strength` knob maps to MCTS sims, temperature, ε-noise, and choice of policy class (ADR-009) |

Every PRD requirement is mapped. No requirement is unaccounted for.

---

## Layer Definitions

### Domain Layer (`python/src/helperbot/domain/`)

**Contains:** Game-abstraction value objects, action taxonomy, reward function, policy interface, encoding schema.
**Rule:** Pure Python. No PyTorch imports. No keyteki imports. No I/O. No subprocess. The encoding schema defines the layout but the tensor materialization (which uses PyTorch) lives in the infrastructure-side adapter that consumes the schema.

Key types:
- `Action` — `{kind: ActionKind, payload: Mapping}` — mirrors keyteki's `cardClicked`/`menuButton` 1:1.
- `GameState` — opaque engine view + deterministic content hash.
- `Observation` — schema-typed dataclass; the *what*, not the tensor.
- `Outcome` — `winner | loser | disconnected | internal_error`.
- `Reward` — float in `[-1, 1]`.
- `Episode` — sequence of `(observation, mcts_visits, action, reward)` tuples.
- `Policy` — protocol: `select_action(observation, legal_actions, *, simulations=None) -> Action`.
- `EncodingSchema` — vocabulary + feature layout (importable as JSON for the Node side).

Domain errors: `IllegalActionError`, `GameAbortedError`, `EncoderUnknownCardError`, `InvalidDeckError`.

### Application Layer (`python/src/helperbot/application/`)

**Contains:** Use cases (one per CLI verb) and port interfaces.
**Rule:** Imports from domain only. Defines ports as `Protocol` interfaces. Never imports from infrastructure.

Use cases:
- `RunSelfPlayEpisode` — drives one game end-to-end, returns an Episode.
- `TrainPolicy` — orchestrates self-play workers, replay buffer, gradient updates, periodic eval, checkpointing. Inner loop uses PyTorch directly (pragmatic exception).
- `EvaluateBot` — N-game matchup, returns `EvaluationReport`.
- `PlayLiveGame` — connects via local-lobby or live adapter, plays one game.
- `ExportInferenceBundle` — bundles checkpoint → ONNX + encoder schema + manifest.
- `ReplayGame` — reconstructs a recorded game step-by-step.

Ports:
- `IGameEngine` — `start_game(deck_a, deck_b, seed) -> Handle`, `observe(handle) -> StateView`, `apply_action(handle, action) -> StateView`, `close(handle)`.
- `IReplayStore` — `write(episode)`, `read(game_id) -> Episode`, `list() -> Iterable[GameId]`.
- `ICheckpointStore` — `save(checkpoint, run_id, step)`, `load(run_id, step) -> Checkpoint`.
- `IRunRecorder` — `start_run(config, seed, git_commit) -> RunId`, `record_metric(name, value, step)`, `finalize(summary)`.
- `IMetricsSink` — `emit(name, value, step, tags)`.

### Infrastructure Layer (`python/src/helperbot/infrastructure/` and all of `node/src/`)

**Contains:** Adapters implementing application ports, CLI entry points, PyTorch model code, all Node code.
**Rule:** Imports from application and domain. Nothing imports it.

Adapters:
- `HeadlessEngineAdapter` (spawns Node `engine-bridge.js`, JSONL stdio).
- `LocalLobbyEngineAdapter` (spawns Node `local-lobby-bridge.js`, socket.io to local).
- `LiveEngineAdapter` (spawns Node `live-bridge.js`, socket.io to thecrucible.online).
- `JsonlReplayStore`, `DiskCheckpointStore`, `DiskRunRecorder`, `JsonlMetricsSink`.

Policies (infrastructure because they import PyTorch / depend on state encoders):
- `RandomPolicy`, `HeuristicPolicy`, `NeuralPolicy`, `MctsPolicy`.

Entry points:
- `helperbot` CLI (Typer) — see PRD §9.1.
- Node bridges (`engine-bridge.js`, `local-lobby-bridge.js`, `live-bridge.js`) — long-running stdio JSONL servers.

---

## Data Flow

Primary use case: **one self-play training episode** (REQ-004 + REQ-009 inner loop).

1. CLI invocation `helperbot train --config configs/train.yaml --seed 42` constructs `TrainPolicy` with concrete adapters injected.
2. `TrainPolicy` calls `IRunRecorder.start_run(config, seed, git_commit)` and spawns N self-play workers (Python `multiprocessing` with `spawn` start method).
3. Each worker constructs a `RunSelfPlayEpisode` use case bound to: `HeadlessEngineAdapter`, `JsonlReplayStore`, current `MctsPolicy` wrapping the latest `NeuralPolicy` checkpoint.
4. `RunSelfPlayEpisode.execute(policy_a, policy_b, deck_a, deck_b, seed)` calls `IGameEngine.start_game(...)` → adapter writes `{"cmd":"start_game",...}` to its Node subprocess stdin → reads `{"event":"game_started","game_id":...}` from stdout.
5. Loop: `IGameEngine.observe(handle)` → encoder produces an Observation tensor → `MctsPolicy.select_action(obs, legal, simulations=N)` runs N tree simulations using the network for prior+value, returns `(action, mcts_visits)` → episode buffer appends `(obs, mcts_visits, action, reward=None)` → `IGameEngine.apply_action(handle, action)` → next state.
6. Terminal state arrives (`{"terminal":{"winner":"a","reason":"keys-forged"}}`); rewards filled in (+1 winner / -1 loser) for every position in the episode.
7. `IReplayStore.write(episode)` writes `replays/<game-id>.jsonl`.
8. Episode tuples push to the shared replay buffer (RAM window + disk persistence).
9. `IGameEngine.close(handle)` releases the subprocess game slot; subprocess is reused for the next episode (recycled every M games).
10. The trainer process samples minibatches from the replay buffer, computes loss = `cross_entropy(net.policy, mcts_visits) + mse(net.value, reward) + l2_reg`, gradient step with AdamW. Every K steps invokes `ICheckpointStore.save(...)` and emits metrics via `IMetricsSink`. Every L steps invokes `EvaluateBot` against the previous best and against the heuristic baseline; promotes the new checkpoint as the self-play network if it wins by margin.

**Play-time data flow** (REQ-002, REQ-003) is identical at the application layer; only the adapter and the `Policy` change. In local-lobby and live deployment the Node side runs `local-lobby-bridge.js` or `live-bridge.js` respectively, with no Python subprocess. The Node-side policy is selected by the configured strength tier (REQ-021): low tiers run a heuristic or pure-network policy; the `strong` / `expert` / `max` tiers run a Node-side PUCT MCTS (mirroring the Python implementation) over a **mirror** of the game state — a local keyteki instance kept in lockstep with the canonical game by replaying every observed action. Hidden information (opponent's hand, deck order, undrawn cards) is handled by **determinization**: the mirror samples plausible hidden states consistent with the observation history, runs MCTS over each sample, and ensembles the visit counts. The bot never reads opponent-hidden fields from any observation it was given — the cheating boundary is enforced architecturally by giving play-time `MctsPolicy` a different state-access port than self-play `MctsPolicy` (see Search-Time Game Model below). On thecrucible.online (REQ-003) the only operational difference vs. local-lobby is the per-move time budget imposed by the ladder clock, which caps the maximum simulation count for a given strength tier.

---

## Search-Time Game Model

Per ADR-009, MCTS operates in two distinct modes that differ in what the search may observe:

- **Self-play search (training only).** We control both seats; there is no human opponent. The search consumes a `IPerfectInfoEngineAccess` port that exposes the full game state including both players' hidden information. State branching is provided by a `snapshot(handle) -> blob` / `restore(blob) -> handle` RPC on the engine bridge. This is the data-improvement step that AlphaZero relies on; the resulting `(observation, mcts_visits, action, reward)` tuples become training targets for `NeuralPolicy`.
- **Play-time search (any human-vs-bot game — local-lobby and live).** The search consumes a `IDeterminizedEngineAccess` port whose only window into hidden state is a sampled determinization. The mirror engine is initialized from observed game state, advances on every observed action, and reconciles to observed outcomes when stochastic card effects resolve. MCTS runs N simulations over each of K determinizations; visit counts are averaged. **The play-time MctsPolicy cannot construct an `IPerfectInfoEngineAccess`** — that capability is not exported across the play-time package boundary, so cheating is a compile-time / import-time impossibility, not a runtime convention.

The strength configuration (REQ-021) is the user-facing surface of this model. A single `strength` parameter selects:

| Tier | Policy | MCTS sims | Temperature | ε-noise |
|---|---|---|---|---|
| `random` | `RandomPolicy` | n/a | n/a | n/a |
| `beginner` | `HeuristicPolicy` | n/a | n/a | configurable |
| `casual` | `NeuralPolicy` | n/a | high | optional |
| `intermediate` | `NeuralPolicy` | n/a | low | none |
| `strong` | `MctsPolicy` (play-time) | low (e.g. 50) | low | none |
| `expert` | `MctsPolicy` (play-time) | medium (e.g. 200) | low | none |
| `max` | `MctsPolicy` (play-time) | bounded by per-move time budget | low | none |

Strength tiers are uniform across local-lobby and live in algorithm; only the per-move time budget caps the achievable sim count for `max` on the live ladder.

---

## External Dependencies

| Dependency | Purpose | Integration point | Failure handling |
|---|---|---|---|
| keyteki engine source | KeyForge rules + state | `node/src/bridge/in-process-engine.js` lifts `gameflowwrapper.js` patterns | Engine errors caught by `router.handleError`; surface as `GameAbortedError`; episode marked failed but training continues |
| socket.io-client (Node) | Local lobby + live transport | `local-lobby-bridge.js`, `live-bridge.js` | Bounded reconnect attempts; on giveup, emit `bot-disconnected` outcome |
| onnxruntime-node | Live-side ONNX inference | `node/src/inference/onnx-policy.js` | Fail-fast at session creation; missing model = explicit startup error |
| PyTorch | Training + ONNX export | `python/src/helperbot/infrastructure/policies/neural_policy.py`, `export_inference_bundle.py` | CUDA-unavailable when expected = fail fast (REQ-007 error handling) |
| onnx (Python) | Export validation | `export_inference_bundle.py` | Export-shape mismatch = fail fast |
| keyteki-json-data | Card vocabulary | `EncodingSchema` build step | Missing card on schema build = explicit `EncoderUnknownCardError` |

---

## Key Decisions

These are the ADRs that shape the architecture. Each has its own file in `docs/decisions/`.

| ADR | Decision | Choice Made | Trade-off accepted |
|---|---|---|---|
| 001 | Python↔Node IPC mechanism | Stdio JSONL framing | Per-action serialization overhead (sub-millisecond; negligible given MCTS dominates wall-clock) |
| 002 | Hexagonal layering scope | Hexagonal everywhere except training inner loop | Looser purity in `TrainPolicy`; in exchange for not fighting PyTorch |
| 003 | Card-identity encoding | Embedding table with deterministic vocabulary | Cold-start: random init embeddings need many self-play games before they're meaningful |
| 004 | Self-play / training cadence | Continuous interleaved (KataGo/Leela style) | More complex worker coordination than strict-alternation AlphaZero |
| 005 | Reward signal | Pure terminal (+1/-1), no shaping | Slower credit assignment; in exchange: avoids policy collapse to greedy aember farming |
| 006 | Node subprocess lifecycle | One persistent process, recycled every N games | Possible memory drift between recycles |
| 007 | Repo structure | Monorepo (`python/` + `node/` + existing `keyteki/`) | Contributors need both toolchains; in exchange: atomic cross-language commits |
| 008 | REQ-008 reproducibility tolerance | ≤ 2pp win-rate delta over 200 games | Bit-equality is mechanically infeasible; CIs are wider than the tolerance band, so a passing run is real signal |
| 009 | Search-time game model | Perfect-info MCTS in self-play, determinized MCTS at play time, single `strength` runtime knob | Adds snapshot/restore RPC and mirror-engine sync as bounded engineering work; rejects MuZero (research risk) and policy-only (insufficient strength ceiling) |

---

## Folder Structure

```
helper-bot/                          (repo root)
├── docs/                            (PRD, architecture, tasks, decisions, tech-stack, status.md)
├── keyteki/                         (engine source — never modify)
├── python/                          (Python package — trainer + bot logic)
│   ├── pyproject.toml
│   ├── uv.lock
│   ├── src/helperbot/
│   │   ├── domain/
│   │   │   ├── action.py
│   │   │   ├── state.py
│   │   │   ├── outcome.py
│   │   │   ├── episode.py
│   │   │   ├── policy.py
│   │   │   ├── errors.py
│   │   │   └── encoding/
│   │   │       ├── schema.py
│   │   │       └── encoder.py
│   │   ├── application/
│   │   │   ├── ports/
│   │   │   │   ├── game_engine.py
│   │   │   │   ├── replay_store.py
│   │   │   │   ├── checkpoint_store.py
│   │   │   │   ├── run_recorder.py
│   │   │   │   └── metrics_sink.py
│   │   │   └── usecases/
│   │   │       ├── run_self_play_episode.py
│   │   │       ├── train_policy.py
│   │   │       ├── evaluate_bot.py
│   │   │       ├── play_live_game.py
│   │   │       ├── export_inference_bundle.py
│   │   │       └── replay_game.py
│   │   ├── infrastructure/
│   │   │   ├── adapters/
│   │   │   │   ├── headless_engine.py
│   │   │   │   ├── local_lobby_engine.py
│   │   │   │   ├── live_engine.py
│   │   │   │   ├── jsonl_replay_store.py
│   │   │   │   ├── disk_checkpoint_store.py
│   │   │   │   ├── disk_run_recorder.py
│   │   │   │   └── jsonl_metrics_sink.py
│   │   │   ├── policies/
│   │   │   │   ├── random_policy.py
│   │   │   │   ├── heuristic_policy.py
│   │   │   │   ├── neural_policy.py
│   │   │   │   └── mcts_policy.py
│   │   │   └── cli/
│   │   │       └── helperbot_cli.py
│   │   └── __main__.py
│   └── tests/
│       ├── unit/
│       │   ├── domain/
│       │   └── application/
│       ├── integration/
│       │   └── infrastructure/
│       └── e2e/
├── node/                            (Node package — engine bridge + inference runtime)
│   ├── package.json
│   ├── src/
│   │   ├── bridge/
│   │   │   ├── protocol.js
│   │   │   ├── in-process-engine.js
│   │   │   ├── engine-bridge.js
│   │   │   ├── local-lobby-bridge.js
│   │   │   └── live-bridge.js
│   │   └── inference/
│   │       ├── onnx-policy.js
│   │       └── encoder.js
│   └── test/
│       ├── unit/
│       └── integration/
├── runs/                            (gitignored)
├── replays/                         (gitignored)
├── evaluations/                     (gitignored)
├── releases/                        (committed; ONNX bundles are small enough)
├── .github/workflows/
│   └── ci.yml
└── README.md
```

---

## Testing Strategy

| Layer | Test type | What is tested | Mocking strategy |
|---|---|---|---|
| Domain | Unit (pytest) | Pure logic: action validation, encoding schema, episode reward back-fill, outcome semantics | No mocks — pure functions |
| Application | Unit (pytest) | Use case orchestration: `RunSelfPlayEpisode`, `EvaluateBot`, `TrainPolicy` skeletons | Mock all ports via `Protocol` doubles; never mock the engine |
| Infrastructure (Python adapters) | Integration (pytest) | Real Node subprocess spawning, real socket.io client against a local keyteki | Real keyteki engine (running via `gameflowwrapper`-style construction); no rule mocks |
| Infrastructure (Node bridge) | Integration (vitest) | Random-vs-random and heuristic-vs-random complete legally end-to-end | Real keyteki engine |
| Cross-language | E2E (pytest, slow-marked) | Train smoke run → export ONNX → load in Node → output parity | Real PyTorch + real onnxruntime-node |

The **outside-in test gateway** (REQ-017): every phase opens with the integration/E2E test that defines its done condition. Implementation is filled in until that test passes. Unit tests are added alongside each implementation file and gated by the coverage floor (REQ-018).

---

## Performance & Quality Targets

Measurable targets only; aspirational language is excluded.

- **Self-play throughput target (informational, not gating):** ≥ 5 episodes/minute on RTX 3050 with 100 MCTS simulations per move, 30-turn average game length. If we fall below this, MCTS simulations or model size must be reconsidered.
- **Engine adapter overhead:** Node subprocess round-trip per action ≤ 5ms p95 (measured via the metrics sink). If exceeded, reconsider IPC mechanism (would supersede ADR-001).
- **REQ-012 strength:** ≥ 95% win rate vs random over 200 games.
- **REQ-013 strength:** ≥ 60% win rate vs heuristic over 200 games (95% CI lower bound ≥ 55%).
- **REQ-014 reliability:** ≥ 99% legal-completion rate over the most recent 1000 games.
- **REQ-018 coverage:** ≥ 80% on domain + application layers.
- **REQ-019 parity:** PyTorch and ONNX outputs match within `1e-4` absolute tolerance on a fixed test state.
