# pytest — Tech Stack Reference

**Pinned version:** pytest 8.x.
**Fetched:** 2026-05-05
**Canonical docs:** <https://docs.pytest.org/en/stable/>
**Context7 ID:** `/websites/pytest_en_stable`

---

## Plugins in use

| Plugin | Purpose |
|--------|---------|
| `pytest-cov` | Coverage measurement; CI gates on coverage floor (REQ-018) |
| `pytest-asyncio` | Async test support for IPC adapters |
| `pytest-xdist` | Parallel test execution (`pytest -n auto`) |
| `hypothesis` | Property-based tests for the action-space and observation encoders |

## Project-specific patterns

### Layered test layout

```
python/tests/
  unit/
    domain/             # Pure logic. No I/O. No PyTorch fixtures.
    application/        # Use-case orchestration. All ports mocked via interfaces.
  integration/
    infrastructure/     # Hits real keyteki engine via Node IPC; real disk I/O.
  e2e/                  # End-to-end flows: train → eval → export → Node-load.
```

CI runs `unit` on every commit; `integration` on every PR; `e2e` nightly + on tag.

### Engine-adapter integration tests (the gateway — REQ-014, REQ-001)

Engine adapter tests spawn a Node subprocess running `node/test-harness/serve-game.js` (a thin wrapper over `GameFlowWrapper` from keyteki's own test helpers), drive a complete game with a random policy on both sides, and assert: zero illegal-action errors, game terminates in a legal state, replay JSONL is well-formed.

```python
@pytest.fixture
def engine_subprocess() -> Generator[EngineProcess, None, None]:
    proc = EngineProcess.spawn()
    try:
        yield proc
    finally:
        proc.shutdown()

def test_random_vs_random_completes_legally(engine_subprocess: EngineProcess) -> None:
    outcome = play_one_game(engine_subprocess, policy_a=random_policy, policy_b=random_policy)
    assert outcome.terminal_reason == "keys-forged"
    assert outcome.errors == []
```

### No mocked engine

Tests must hit the real keyteki engine via the Node subprocess — never a Python-side mock of game rules. Mocking the engine is a footgun: we'd train against bugs in our mock, not the real engine. (Mirrors the global feedback memory pattern: integration tests must hit real systems.)

### Fixtures

- `seeded_rng` — autouse, sets numpy/torch/python random seeds from a deterministic pytest-collected hash.
- `tmp_run_dir` — per-test scratch directory under `tmp_path`.
- `card_pool_smallset` — small subset of card data for fast unit tests; `card_pool_full` for integration.

### Coverage thresholds

Configured in `pyproject.toml`:

```toml
[tool.coverage.report]
fail_under = 80
```

CI runs `pytest --cov=helperbot --cov-fail-under=80`.

## Gotchas

- **Engine subprocesses leak** on test failure. Use the `engine_subprocess` fixture (above) which always shuts down in `finally`. Never spawn a Node process bare in a test body.
- **Long-running e2e tests** must be marked `@pytest.mark.slow` and excluded from the default run.
- **Hypothesis flakiness:** when generating game states, set `deadline=None` for self-play strategies — MCTS is too slow for hypothesis's default 200ms cap.

## When to query context7

For fixture scoping rules, parametrize patterns, or `asyncio` mode questions, query `/websites/pytest_en_stable`.

## CI invocation (REQ-016)

The Python CI job at `.github/workflows/ci.yml` runs:

```bash
uv sync --frozen
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests
uv run pytest --cov=helperbot --cov-report=term-missing --cov-fail-under=80
```

`--cov=helperbot --cov-report=term-missing --cov-fail-under=80` is also baked into `addopts` in `pyproject.toml`, so a bare `uv run pytest` enforces the same gate locally. Override locally with `--no-cov` only when iterating on a single failing test; never bypass the gate in CI.

The CI workflow checks out submodules with `submodules: recursive` so `keyteki/` is available when integration tests start using it (Phase 1+).
