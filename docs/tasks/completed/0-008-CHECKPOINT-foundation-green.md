---
id: 0-008
title: HUMAN CHECKPOINT — Foundation green; CI passes on empty scaffold
status: completed
phase: 0
prd-ref: REQ-016, REQ-017
created: 2026-05-05
updated: 2026-05-05
---

## Objective

End-of-Phase-0 human-validation checkpoint. The developer (Guilherme) confirms in-person that the toolchain, CI, hooks, and architectural enforcement are all wired correctly before any production code is written. This is the first instance of the REQ-017 phase-validation pattern; getting it right sets the precedent for all subsequent phases.

## Context

### Read (required before starting)

- All phase-0 task files in `docs/tasks/completed/0-*.md`
- `docs/status.md` (current state)

### Write (every file that will change)

- `docs/tasks/completed/0-008-CHECKPOINT-foundation-green.md` — append a `## Sign-off` section with the developer's confirmation date and any noted issues
- `docs/status.md` — update phase to 1, set `Resume Here` to `Read docs/tasks/backlog/1-001-jsonl-protocol-spec.md and begin Phase 1.`

### Depends on

- 0-001, 0-002, 0-003, 0-004, 0-005, 0-006, 0-007 (all of Phase 0)

## Acceptance Criteria

- [ ] All Phase 0 tasks are in `docs/tasks/completed/`
- [ ] CI shows a green run on the latest commit
- [ ] `cd python && uv run pre-commit run --all-files` exits 0
- [ ] `cd python && uv run lint-imports && uv run pytest` exits 0
- [ ] `cd node && npm test` exits 0
- [ ] Developer manually inspects: `git submodule status keyteki` (pinned), `cat .gitmodules`, `cat .pre-commit-config.yaml`, `cat .github/workflows/ci.yml` — confirms each looks intentional
- [ ] Developer signs off in this file's `## Sign-off` section

## Verification

```bash
cd python && uv run pre-commit run --all-files && uv run lint-imports && uv run pytest && cd ../node && npm test && cd .. && git submodule status keyteki
```

Expected: all commands exit 0; submodule status line is clean. Developer then confirms by editing this file's `## Sign-off`.

## Notes

**This is a human checkpoint** — the BUILD agent must not auto-mark this completed. After verification commands pass, the agent leaves the task in `review/` and prompts the developer for explicit sign-off.

## Sign-off

**Date:** 2026-05-05
**Signed-off-by:** Guilherme

Verification chain confirmed green by the developer after the BUILD agent's run:

- `cd python && uv run pre-commit run --all-files` → exit 0 (11 hooks).
- `uv run lint-imports` → exit 0 (`Contracts: 2 kept, 0 broken.`).
- `uv run pytest` → 7/7 passed; scoped coverage on `helperbot.domain` + `helperbot.application` reports 100% (no real code yet, package imports register as 0/0 which counts as full coverage under the gate).
- `cd node && npm test` → 1/1 passed (vitest smoke test asserts `onnxruntime-node` exposes `InferenceSession` and `Tensor`).
- `git submodule status keyteki` → `d52c69bb03adcf0386ef6992bf1d208af66ee77a keyteki (3.0.0-450-gd52c69bb0)`.

Manual inspection: `.gitmodules`, `.pre-commit-config.yaml`, and `.github/workflows/ci.yml` reviewed; each looks intentional. Phase 0 is closed. Phase 1 may begin (`docs/tasks/backlog/1-001-jsonl-protocol-spec.md`).
