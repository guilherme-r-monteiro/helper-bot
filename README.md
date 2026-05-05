# HelperBot

HelperBot is a machine-learning agent that plays KeyForge end-to-end through the open-source [keyteki](https://github.com/keyteki/keyteki) engine that powers thecrucible.online. Its primary purpose is to be a 24/7 training partner for human players; its secondary purpose is to serve as a structured research project exploring AlphaZero-style self-play reinforcement learning (MCTS + learned policy/value network) on a stochastic, large-action-space card game.

The system has three integration modes that share one logical "play a game" port: a headless in-process binding for training and benchmarks, a local-lobby integration over keyteki's socket protocol for human testing, and a live deployment connecting outbound to thecrucible.online for community play. Training runs in Python with PyTorch; inference at live-play time runs in Node.js alongside keyteki via an exported ONNX bundle. Code is organized in hexagonal / DDD layers, gated by a CI pipeline from day one.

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

[MIT](LICENSE).
