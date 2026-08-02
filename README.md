# HelperBot

HelperBot is a machine-learning agent that plays KeyForge end-to-end through the open-source [keyteki](https://github.com/keyteki/keyteki) engine that powers thecrucible.online. Its primary purpose is to be a 24/7 training partner for human players; its secondary purpose is to serve as a structured research project exploring AlphaZero-style self-play reinforcement learning (MCTS + learned policy/value network) on a stochastic, large-action-space card game.

The system has three integration modes that share one logical "play a game" port: a headless in-process binding for training and benchmarks, a local-lobby integration over keyteki's socket protocol for human testing, and a live deployment connecting outbound to thecrucible.online for community play. Training runs in Python with PyTorch; inference at live-play time runs in Node.js alongside keyteki via an exported ONNX bundle. Code is organized in hexagonal / DDD layers, gated by a CI pipeline from day one.

## Project status — paused, and unfinished

This is an honest snapshot, not a pitch.

**134 commits across 8 branches, all written between 2026-05-05 and 2026-05-11 — seven days.
Nothing has been committed since.** The project is paused, not abandoned and not maintained.
No release has been cut, no model is published, and there is no bot playing on
thecrucible.online today.

What does exist and works: the hexagonal domain layer, the replay system, the eval harness,
the neural policy, and phase-6 search-time game modelling, each with tests and CI green at the
point work stopped. What does not exist: a trained agent of demonstrated strength, the live
deployment path end to end, and the long-run training results the architecture was built to
support.

Read it as a design and engineering artifact — architecture, ADRs, test strategy, and the
spec-driven process in [`docs/`](docs/) are the point. If you are looking for a working
KeyForge opponent, this is not that yet.

## Repository layout

```
helper-bot/
├── docs/        Product, architecture, decisions, tasks, status (start here)
├── keyteki/     Pinned engine source — Git submodule, never modified
├── python/      Python package (uv + ruff + mypy + pytest)
├── node/        Node package (npm + eslint + prettier + vitest + onnxruntime-node)
└── ...
```

## Where to start (docs)

- **Current state and resume point:** [`docs/status.md`](docs/status.md)
- **Product requirements:** [`docs/prd/full-prd.md`](docs/prd/full-prd.md), [`docs/prd/quick-prd.md`](docs/prd/quick-prd.md)
- **Architecture:** [`docs/architecture/README.md`](docs/architecture/README.md)
- **Architectural decisions:** [`docs/decisions/index.md`](docs/decisions/index.md)
- **Phased task plan:** [`docs/tasks/README.md`](docs/tasks/README.md)
- **Tech-stack references:** [`docs/tech-stack/`](docs/tech-stack/)

## Local setup

Clone with the submodule:

```bash
git clone --recurse-submodules <repo-url> helper-bot
cd helper-bot
```

If you cloned without `--recurse-submodules`:

```bash
git submodule update --init --recursive
```

### Python toolchain

```bash
cd python
uv sync
uv run ruff check . && uv run ruff format --check . && uv run mypy src tests
uv run pytest
```

### Pre-commit hooks (recommended)

After `uv sync`, install the local pre-commit hooks once per clone:

```bash
cd python && uv run pre-commit install
```

Hooks mirror the CI pipeline (ruff, mypy, prettier, eslint, plus repo hygiene) and run automatically on `git commit`.

### Node toolchain

```bash
cd node
npm install
npm run lint && npm run format && npm test
```

## Running CI locally

CI runs the same Python and Node verification chains in parallel. The full local equivalent is:

```bash
( cd python && uv sync && uv run ruff check . && uv run ruff format --check . && uv run mypy src tests && uv run pytest ) && \
( cd node   && npm install && npm run lint && npm run format && npm test )
```

## License

HelperBot's own code is [MIT](LICENSE).

The [`keyteki`](https://github.com/keyteki/keyteki) engine is included as a **Git submodule**,
not vendored — this repository tracks only a commit pointer, and none of keyteki's source is
redistributed here. keyteki is licensed **AGPL-3.0**. Anyone running HelperBot against it, and
in particular anyone deploying it as a network service, is bound by AGPL-3.0 for that
component. The submodule is pinned and never modified.
