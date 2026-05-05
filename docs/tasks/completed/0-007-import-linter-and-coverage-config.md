---
id: 0-007
title: import-linter for hexagonal layer rules + coverage config
status: completed
phase: 0
prd-ref: REQ-015, REQ-018
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Configure `import-linter` to mechanically enforce the hexagonal dependency direction (REQ-015) and tune `pytest-cov` to enforce the 80% floor (REQ-018) only on the layers that matter (domain + application). Without this, the architectural rule and coverage gate are aspirational.

## Context

### Read (required before starting)

- `docs/architecture/README.md#layer-definitions`
- `docs/decisions/002-hexagonal-with-training-exception.md` — the named exception for `train_policy.py`
- `docs/prd/full-prd.md#REQ-015` and `#REQ-018`

### Write (every file that will change)

- `python/pyproject.toml`:
  - Add `import-linter` to dev deps
  - Add `[tool.importlinter]` section with three contracts:
    1. `domain` may not import from `application` or `infrastructure`
    2. `application` may not import from `infrastructure`
    3. **Exception**: `application.usecases.train_policy` may import torch (named exception per ADR-002)
  - Add `[tool.coverage.run]` source list scoped to `helperbot.domain` + `helperbot.application`
  - `[tool.coverage.report] fail_under = 80`
- `.github/workflows/ci.yml` — append `lint-imports` step in the python job after mypy
- `python/tests/integration/test_layer_rules.py` — sanity test that runs `lint-imports` programmatically and asserts zero violations

### Depends on

- 0-001 (Python package)
- 0-005 (CI pipeline)

## Acceptance Criteria

- [ ] `cd python && uv run lint-imports` exits 0 on the current scaffold
- [ ] Adding a deliberate violation (e.g. `from helperbot.infrastructure import x` inside a domain file) makes `lint-imports` exit non-zero
- [ ] `cd python && uv run pytest --cov=helperbot.domain --cov=helperbot.application --cov-fail-under=80` runs (will pass trivially while there's almost no code to cover)
- [ ] CI workflow includes the `lint-imports` step

## Verification

```bash
cd python && uv run lint-imports && grep -c 'lint-imports' ../.github/workflows/ci.yml
```

Expected: lint-imports exits 0; CI mentions `lint-imports` (≥1 match).

## Notes

## Review Notes

- `uv run lint-imports` exits 0 with `Contracts: 2 kept, 0 broken.` on current scaffold.
- Deliberate-violation probe (`src/helperbot/domain/_review_probe.py` importing `helperbot.infrastructure`) caused exit 1 with `Hexagonal layers ... BROKEN`; probe deleted.
- Integration tests `tests/integration/test_layer_rules.py` pass standalone (`--no-cov`) and within full pytest suite.
- `uv run pytest --cov=helperbot.domain --cov=helperbot.application --cov-fail-under=80` passes (100% trivial coverage; 7 tests).
- `pyproject.toml` has `import-linter>=2.0` in dev deps, `[tool.importlinter]` with `root_package = "helperbot"`, `include_external_packages = true`, layers contract for infrastructure ← application ← domain, and forbidden-torch contract with `unmatched_ignore_imports_alerting = "none"` and the train_policy / neural_policy / mcts_policy ignore exceptions per ADR-002. `[tool.coverage.run] source` scoped to domain+application; `[tool.coverage.report] fail_under = 80`; pytest `addopts` includes coverage flags.
- `.github/workflows/ci.yml` includes the `Layer rules (lint-imports)` step after mypy and before pytest; pytest step uses `--cov=helperbot.domain --cov=helperbot.application`.
- All layer `__init__.py` files are 0 bytes (empty, no comments). Test file contains no comments.
