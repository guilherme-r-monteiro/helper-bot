---
id: 0-004
title: Repo-root scaffolding (.gitignore, README, LICENSE)
status: completed
phase: 0
prd-ref: REQ-015
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Create the repo-root files that anchor a public-shareable repository: `.gitignore` (ignoring runs, replays, evaluations, venvs, node_modules, build artifacts), an MIT `LICENSE` (REQ constraint), and a top-level `README.md` orienting new contributors to `docs/` and the dual Python+Node toolchain.

## Context

### Read (required before starting)

- `docs/architecture/README.md#folder-structure` — directories that need to be gitignored
- `docs/prd/full-prd.md#10-constraints--non-requirements` — MIT license constraint

### Write (every file that will change)

- `.gitignore` — Python (`__pycache__/`, `.venv/`, `*.egg-info/`), Node (`node_modules/`, `*.log`), runtime artifacts (`runs/`, `replays/`, `evaluations/`, `*.onnx` outside `releases/`), IDE (`.vscode/`, `.idea/`), OS (`.DS_Store`)
- `LICENSE` — MIT license, copyright Guilherme, year 2026
- `README.md` — one-page overview: what HelperBot is (one paragraph from `quick-prd.md`), how to set up the dual toolchain (`python/` and `node/`), where to find docs (`docs/status.md` as the entry point), how to run CI locally
- `.editorconfig` — UTF-8, LF line endings, 4-space indent for Python, 2-space for Node/JSON

### Depends on

- None

## Acceptance Criteria

- [ ] `git status --ignored` shows `runs/`, `replays/`, `evaluations/`, `node_modules/`, `__pycache__/` as ignored
- [ ] `LICENSE` first line begins with `MIT License`
- [ ] `README.md` includes links to `docs/status.md`, `docs/prd/full-prd.md`, `docs/architecture/README.md`
- [ ] `.editorconfig` exists and declares the indent rules above

## Verification

```bash
git status --ignored | grep -E 'runs|replays|evaluations|node_modules' && head -1 LICENSE && grep -c 'docs/status.md' README.md
```

Expected: at least one match per ignored path; LICENSE first line `MIT License`; README contains exactly one `docs/status.md` reference.

## Notes

## Review Notes

Reviewed 2026-05-05. PASS.

- `git status --ignored` shows `runs/`, `replays/`, `evaluations/`, `node/node_modules/`, `python/src/helperbot/__pycache__/`, and `python/tests/__pycache__/` as ignored — all required patterns match.
- `LICENSE` first line is `MIT License`; copyright reads "Copyright (c) 2026 Guilherme Rodrigues Monteiro".
- `README.md` contains exactly one link each to `docs/status.md`, `docs/prd/full-prd.md`, and `docs/architecture/README.md`.
- `.editorconfig` declares UTF-8 charset, LF line endings, 4-space indent for `*.py`, and 2-space indent for `*.{js,jsx,ts,tsx,mjs,cjs,json,jsonc}`.
- `.gitignore` covers Python (`__pycache__/`, `.venv/`, `*.egg-info/`), Node (`node_modules/`, `*.log`), runtime (`runs/`, `replays/`, `evaluations/`, `*.onnx` with `!releases/**/*.onnx` exception), IDE (`.vscode/`, `.idea/`), and OS (`.DS_Store`, `Thumbs.db`).
