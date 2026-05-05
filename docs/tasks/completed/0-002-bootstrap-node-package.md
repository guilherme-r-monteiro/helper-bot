---
id: 0-002
title: Bootstrap Node package with vitest, eslint, onnxruntime-node
status: completed
phase: 0
prd-ref: REQ-015
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Create the `node/` package skeleton with vitest as test runner (mirroring keyteki's choice), eslint+prettier for code quality, and pinned dependencies on `onnxruntime-node` and `socket.io-client`. Without this, Phase 1's E2E gateway cannot be built.

## Context

### Read (required before starting)

- `docs/architecture/README.md#folder-structure` — `node/` target layout
- `docs/tech-stack/onnx.md` — pinned `onnxruntime-node` version
- `keyteki/package.json` — for reference of vitest/eslint config the engine uses
- `keyteki/vitest.config.mjs` — same

### Write (every file that will change)

- `node/package.json` — declares deps: `onnxruntime-node ^1.20`, `socket.io-client`, `vitest` (dev), `eslint` (dev), `prettier` (dev)
- `node/.eslintrc.cjs` — minimal config, extends `eslint:recommended`
- `node/.prettierrc.json` — matches keyteki's settings
- `node/vitest.config.mjs` — test discovery for `node/test/**`
- `node/src/index.js` — minimal export so the package imports cleanly
- `node/test/smoke.test.js` — single vitest test asserting `require('onnxruntime-node')` resolves and exposes `InferenceSession`

### Depends on

- None

## Acceptance Criteria

- [ ] `cd node && npm install` completes with no errors and produces `package-lock.json`
- [ ] `cd node && npx eslint .` exits 0
- [ ] `cd node && npx prettier --check .` exits 0
- [ ] `cd node && npm test` runs vitest, exactly one test passes
- [ ] The smoke test references `onnxruntime-node`'s `InferenceSession` class and asserts it is a function
- [ ] No dependency on a network registry beyond installation; tests run offline

## Verification

```bash
cd node && npm install && npx eslint . && npx prettier --check . && npm test
```

Expected: exit 0; vitest reports `1 passed`.

## Notes

## Review Notes

Verified 2026-05-05 from `./node`:

- `package-lock.json` exists (118.4K) and `node_modules/` is populated — install previously completed without errors.
- `./node_modules/.bin/eslint .` — exit 0.
- `./node_modules/.bin/prettier --check .` — exit 0 ("All matched files use Prettier code style!").
- `npm test` — exit 0. vitest output: `Test Files 1 passed (1)`, `Tests 1 passed (1)` from `test/smoke.test.js`.
- Smoke test references `onnxruntime-node` and asserts `typeof ort.InferenceSession === 'function'` (plus `Tensor`).
- Tests run offline; only `npm install` reaches the network.
- JS sources (`src/index.js`, `test/smoke.test.js`) contain no comments — global no-comments rule satisfied. Config files use only directives required by tooling.

All acceptance criteria satisfied. PASS.
