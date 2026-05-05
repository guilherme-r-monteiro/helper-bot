---
id: 0-005
title: GitHub Actions CI pipeline (Python + Node parallel jobs)
status: completed
phase: 0
prd-ref: REQ-016
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Stand up the CI pipeline that gates every commit on lint, type checks, and tests for both the Python and Node sides. REQ-016 mandates this from day one; without it, Phase 1's E2E gateway has no automated guardrail.

## Context

### Read (required before starting)

- `docs/architecture/README.md#folder-structure`
- `docs/prd/full-prd.md#REQ-016` — exact CI requirement
- `docs/tech-stack/python.md` — Python toolchain
- `docs/tech-stack/pytest.md` — coverage gate config

### Write (every file that will change)

- `.github/workflows/ci.yml` — workflow with two parallel jobs:
  - `python`: setup-python 3.12, install uv, `uv sync`, `ruff check`, `ruff format --check`, `mypy src tests`, `pytest --cov=helperbot --cov-fail-under=80`
  - `node`: setup-node 22, `npm ci` in `node/`, `eslint .`, `prettier --check .`, `vitest run`
  - Both jobs check out submodules so keyteki is available
- `python/pyproject.toml` — append `[tool.pytest.ini_options]` with coverage flags; add `pytest-cov` to dev deps
- `docs/tech-stack/pytest.md` — append a section documenting the CI invocation for future reference

### Depends on

- 0-001 (Python package)
- 0-002 (Node package)
- 0-003 (keyteki submodule)

## Acceptance Criteria

- [ ] Pushing a commit on a feature branch triggers the `python` and `node` CI jobs
- [ ] Both jobs check out submodules (`with: { submodules: 'recursive' }`)
- [ ] `python` job runs ruff, mypy, and pytest with coverage; fails if coverage < 80%
- [ ] `node` job runs eslint, prettier, and vitest
- [ ] Workflow file is valid YAML (parsable by `actionlint` if available, or by `python -c 'import yaml; yaml.safe_load(open(".github/workflows/ci.yml"))'`)

## Verification

```bash
python -c 'import yaml; yaml.safe_load(open(".github/workflows/ci.yml"))' && grep -c 'submodules' .github/workflows/ci.yml && grep -c 'cov-fail-under=80' .github/workflows/ci.yml
```

Expected: yaml parses without error; submodules referenced in both jobs (≥2 matches); coverage gate present (≥1 match).

## Notes

## Review Notes

Reviewed 2026-05-05. All acceptance criteria and verification checks pass.

- `python3 -c 'import yaml; yaml.safe_load(open(".github/workflows/ci.yml"))'` exits 0; YAML is well-formed.
- `grep -c 'submodules' .github/workflows/ci.yml` = 2 (one per job, both with `submodules: recursive`).
- `grep -c 'cov-fail-under=80' .github/workflows/ci.yml` = 1 (in pytest invocation).
- Workflow defines two parallel jobs (`python`, `node`):
  - `python`: checkout w/ submodules, `astral-sh/setup-uv@v3`, `uv python install 3.12`, `uv sync --frozen`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy src tests`, `uv run pytest --cov=helperbot --cov-report=term-missing --cov-fail-under=80`.
  - `node`: checkout w/ submodules, `actions/setup-node@v4` w/ node 22 + npm cache, `npm ci`, `npx eslint .`, `npx prettier --check .`, `npx vitest run`.
- `python/pyproject.toml` has `[tool.pytest.ini_options]` with `addopts` including `--cov=helperbot`, `--cov-report=term-missing`, `--cov-fail-under=80`; `pytest-cov>=6.0.0` is in dev dependency group.
- `docs/tech-stack/pytest.md` includes a "CI invocation (REQ-016)" section documenting the workflow, the bake-in of coverage flags via `addopts`, and submodule checkout.
- Local chain (`ruff check`, `ruff format --check`, `mypy src tests`, `pytest`) all exit 0; pytest reports 88.24% coverage (above the 80% gate).
- No code comments embedded; only YAML `name:` strings used as step labels.
