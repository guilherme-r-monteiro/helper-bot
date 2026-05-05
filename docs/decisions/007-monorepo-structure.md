# ADR 007: Single repository monorepo (Python + Node + keyteki source)

**Status**: Accepted
**Date**: 2026-05-05
**Deciders**: Guilherme, AI pair-programming partner

## Context

The project has three code surfaces: (a) Python package (trainer, bot logic, CLI), (b) Node package (engine bridge, ONNX inference runtime), (c) the existing `keyteki/` working copy (engine source we read but never modify). They are tightly coupled by a shared schema (`state-encoder.json`) and a shared protocol (JSONL frames). A change to the encoder schema is a coordinated cross-language change; a change to the JSONL protocol is the same.

## Decision

All three surfaces live in one Git repository. The directory structure is:

```
helper-bot/
├── docs/      (everything project-level)
├── keyteki/   (engine source — unmodified working copy; gitignored or submoduled)
├── python/    (Python package)
├── node/      (Node package)
└── ...
```

CI runs Python and Node test suites in parallel jobs but in the same workflow file. Cross-language changes (schema, protocol) are landed in single commits/PRs.

## Rationale

- Atomic cross-language commits prevent the "schema changed in Python but not in Node" class of bug at PR boundary.
- Shared CI surface — one place to look at green/red.
- Single PR review per change unit — solo-dev ergonomics.
- No version skew between Python and Node parts; they're always built from the same revision.
- The developer is solo; multi-repo coordination overhead has no upside here.

## Consequences

### Positive
- Encoder-schema changes are inspectable in a single diff (Python schema build + Node encoder + ONNX bundle test).
- New contributors clone one repo and have everything (eventually).
- Tooling unification: ruff/mypy/pytest live in `python/`; eslint/vitest live in `node/`; pre-commit ties both.

### Negative
- Contributors need both Python (uv) and Node (npm) toolchains to run all tests locally. Mitigation: documented in `README.md`; partial development on one side without the other is supported (each side has its own `make test`).
- Repo size grows with `keyteki/` working copy. Mitigation: `keyteki/` is added as a Git submodule pinned to a specific revision (so we control the engine version, but its history isn't duplicated in our repo).

### Neutral
- Release artifacts (ONNX bundles) live in `releases/` committed at the repo level; consumed by the Node side at deployment.

## Alternatives Considered

| Alternative | Pros | Cons | Why Rejected |
|---|---|---|---|
| Two separate repos (helperbot-python, helperbot-node) | Smaller per-repo surface; independent versioning | Schema/protocol changes need coordinated PRs across repos; version skew possible; doubles CI surface | Solo developer; no upside |
| Three repos including a fork of keyteki | Independent control of engine | We never modify keyteki; controlling its source is unnecessary; submodule achieves pinning | Doesn't add value |
| Python-only repo with Node bundled as build artifact | Simpler for Python users | Node code is real source we maintain (engine bridge, ONNX runtime) — not a build artifact | Mismatch between intent and structure |

## Implementation

- [ ] Root `package.json` at repo level for shared tooling (e.g. `husky`/pre-commit)
- [ ] `python/` and `node/` each with their own toolchain
- [ ] `keyteki/` added as a Git submodule pinned to a known-good revision
- [ ] `.github/workflows/ci.yml` runs `python` and `node` jobs in parallel

## Success Metrics

- Cross-language schema changes land in single PRs (verified by reviewing PR history quarterly).
- CI can run end-to-end against keyteki at the pinned revision without reaching out to the network.

## Review Date

Revisit if (a) the Node side becomes large enough to warrant its own release cadence, or (b) external contributors find the dual-toolchain barrier blocking and we want to lower it.

## Implementation Note

**2026-05-05** — `git init` performed at the repo root and `keyteki/` registered as a Git submodule pinned to upstream commit `d52c69bb03adcf0386ef6992bf1d208af66ee77a` (`https://github.com/keyteki/keyteki.git`). The pre-existing `keyteki/.git` working directory was absorbed into `.git/modules/keyteki/` via `git submodule absorbgitdirs`, leaving `keyteki/.git` as a `gitdir:` pointer file. Restore reproducibility verified by `rm -rf keyteki && git submodule update --init keyteki`, which checked the pinned revision out cleanly.
