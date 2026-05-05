---
id: 1-004
title: Node-side E2E gateway — random-vs-random game completes legally
status: backlog
phase: 1
prd-ref: REQ-001, REQ-014
created: 2026-05-05
updated: 2026-05-05
---

## Objective

This is the **Phase 1 gateway test** the user explicitly asked for: a Node-only end-to-end vitest spec that drives the engine-bridge via stdio with uniform-random action selection on both sides, asserts a game terminates legally, and persists a replay for inspection. Until this passes, no further integration work proceeds.

## Context

### Read (required before starting)

- `node/src/bridge/engine-bridge.js` (from 1-003)
- `node/src/bridge/in-process-engine.js` (from 1-002)
- `docs/tech-stack/keyteki.md#three-integration-modes` — for the action-selection mental model
- `docs/architecture/README.md#testing-strategy`

### Write (every file that will change)

- `node/test/e2e/random-vs-random.test.js` — vitest spec, marked long-timeout (≥ 60s):
  - Spawns `engine-bridge.js` as a subprocess
  - Sends `start_game` with two pre-built fixed decks (use a deterministic seeded selection from a small pack)
  - Loop: receive state, pick uniform-random action from `legalActions`, send `apply_action`, until `terminal` arrives
  - Assert `terminal.reason` is one of `keys-forged | conceded`
  - Assert no `error` event was emitted
  - Persist the action-event log to `node/test/e2e/_artifacts/random-vs-random-{timestamp}.jsonl` for human inspection
- `node/test/e2e/_fixtures/deck-a.json`, `node/test/e2e/_fixtures/deck-b.json` — committed minimal valid decks for repeatable tests
- `node/test/e2e/_helpers/random-selector.js` — pure function `pickRandom(legalActions, rng) -> action` with a seedable RNG so the test is deterministic

### Depends on

- 1-001, 1-002, 1-003

## Acceptance Criteria

- [ ] Test runs in ≤ 60 seconds on a typical dev machine
- [ ] Test is deterministic (seeded RNG); rerunning with the same seed produces the same outcome
- [ ] Test passes for at least 5 different seeds (parametrized) — guards against rare termination failures
- [ ] No `error` event is emitted by the bridge during any seeded run
- [ ] Artifact file is written and is valid JSONL (`jq -c '.' on it` works)

## Verification

```bash
cd node && npx vitest run test/e2e/random-vs-random.test.js
```

Expected: all parametrized seeds pass; artifact files appear in `test/e2e/_artifacts/`.

```bash
jq -c '.' node/test/e2e/_artifacts/random-vs-random-*.jsonl > /dev/null
```

Expected: exit 0 (artifact is valid JSONL).

## Notes
