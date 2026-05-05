---
id: 0-006
title: Pre-commit hooks for ruff, eslint, prettier, mypy
status: completed
phase: 0
prd-ref: REQ-016
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Install pre-commit hooks that mirror the CI checks on the developer's local machine, so REQ-016 quality gates fire before code is pushed. Reduces the round-trip time for trivial lint/type fixes.

## Context

### Read (required before starting)

- `docs/tech-stack/python.md` — pre-commit listed in tooling table
- `.github/workflows/ci.yml` — to keep hooks aligned with CI

### Write (every file that will change)

- `.pre-commit-config.yaml` at repo root — hooks:
  - `ruff` (lint + format) on `python/**/*.py`
  - `prettier` on `node/**/*.{js,json}`
  - `eslint` on `node/**/*.js`
  - `mypy` on `python/**/*.py` (with project config)
  - End-of-file fixer + trailing whitespace + JSON lint (built-ins)
- `python/pyproject.toml` — add `pre-commit` to dev deps if missing
- `README.md` — append a setup step: `cd python && uv run pre-commit install`

### Depends on

- 0-005 (CI pipeline — hooks mirror its checks)

## Acceptance Criteria

- [ ] `.pre-commit-config.yaml` declares ruff, prettier, eslint, mypy hooks with pinned versions
- [ ] After `uv run pre-commit install`, `git commit` runs the hooks
- [ ] `pre-commit run --all-files` exits 0 on the current scaffold
- [ ] README mentions the install step

## Verification

```bash
cd python && uv run pre-commit install && uv run pre-commit run --all-files
```

Expected: exit 0 on a clean repository.

## Notes

## Review Notes

- `uv run pre-commit install` succeeded; `.git/hooks/pre-commit` present (630B).
- `uv run pre-commit run --all-files` passed all 11 hooks: end-of-file-fixer, trailing-whitespace, check-json, check-yaml, check-merge-conflict, check-added-large-files, ruff lint, ruff format, mypy, prettier, eslint.
- `.pre-commit-config.yaml` pins all major refs: pre-commit-hooks v5.0.0, ruff-pre-commit v0.15.12, mirrors-prettier v3.1.0, mirrors-eslint v8.56.0. No `master`/`HEAD` refs.
- Ruff lint+format scoped to `^python/.*\.py$`; mypy uses `repo: local` with `cd python && uv run mypy src tests` scoped to `^python/(src|tests)/.*\.py$` (deliberate scope adjustment, accepted).
- Prettier scoped to `^node/.*\.(js|cjs|mjs|json|md)$`; eslint scoped to `^node/.*\.(js|cjs|mjs)$` with `eslint@8.57.1` plus eslint-config-prettier, eslint-plugin-prettier, prettier in additional_dependencies.
- `python/pyproject.toml` line 28: `pre-commit>=4.0.0` in `[dependency-groups] dev`.
- `README.md` line 56: `cd python && uv run pre-commit install` documented.
- Config file is YAML-only with no narrative comments.
