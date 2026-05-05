---
id: 0-003
title: Pin keyteki working copy as a Git submodule
status: completed
phase: 0
prd-ref: REQ-015
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Replace the unmanaged `keyteki/` working copy with a Git submodule pinned to a specific upstream commit, so engine source is reproducible per ADR-007 and CI can fetch a deterministic engine revision.

## Context

### Read (required before starting)

- `docs/decisions/007-monorepo-structure.md` — submodule rationale
- `keyteki/README.md` — find the upstream URL
- Run `cd keyteki && git rev-parse HEAD` to capture current commit (this becomes the pinned revision)

### Write (every file that will change)

- `.gitmodules` — declares `keyteki` submodule pointing at upstream URL
- The repo root index (via `git submodule add`) — registers the submodule at its current commit
- `docs/decisions/007-monorepo-structure.md` — append an `## Implementation Note` section recording the pinned commit hash and date

### Depends on

- None

## Acceptance Criteria

- [ ] `git submodule status` lists `keyteki` with the recorded commit
- [ ] `cat .gitmodules` shows the upstream URL and `path = keyteki`
- [ ] After `rm -rf keyteki && git submodule update --init`, the engine is restored at the pinned commit
- [ ] `cd keyteki && head -1 README.md` still prints `# Keyteki`

## Verification

```bash
git submodule status keyteki && rm -rf keyteki && git submodule update --init keyteki && head -1 keyteki/README.md
```

Expected: submodule status line shows the pinned commit; restoration succeeds; README first line is `# Keyteki`.

## Notes

## Review Notes

**Date:** 2026-05-05
**Verification mode:** Option (b) — non-destructive checks. The destructive verification command (`rm -rf keyteki && git submodule update --init keyteki`) was already executed once during BUILD with `submodule update` exit=0 and README first line restored to `# Keyteki`. Re-running it would unnecessarily hit the network; equivalent state was confirmed via the checks below.

| Check | Outcome |
|---|---|
| `git submodule status keyteki` | PASS — shows `d52c69bb03adcf0386ef6992bf1d208af66ee77a keyteki (3.0.0-450-gd52c69bb0)` |
| `cat .gitmodules` | PASS — declares `path = keyteki` and `url = https://github.com/keyteki/keyteki.git` under `[submodule "keyteki"]` |
| `cat keyteki/.git` | PASS — pointer file with `gitdir: ../.git/modules/keyteki` |
| `ls .git/modules/keyteki` | PASS — real git directory containing `hooks/ info/ logs/ objects/ refs/` |
| `head -1 keyteki/README.md` | PASS — prints `# Keyteki` |
| ADR-007 Implementation Note | PASS — appended with pinned hash `d52c69bb03adcf0386ef6992bf1d208af66ee77a` and date 2026-05-05; documents `git init -b main` at repo root and `git submodule absorbgitdirs` absorption |

**Scope note:** Build agent ran `git init -b main` at the repo root because no parent git repo existed yet. This is implicitly required for `git submodule add` to function and is documented in the ADR Implementation Note. Treated as legitimate scope.

All Acceptance Criteria satisfied. **Result: PASS**.
