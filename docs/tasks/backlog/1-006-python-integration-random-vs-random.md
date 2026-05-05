---
id: 1-006
title: Python integration test — random-vs-random via headless adapter
status: backlog
phase: 1
prd-ref: REQ-001, REQ-014
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Mirror task 1-004 on the Python side: an integration test that drives `HeadlessEngineAdapter` end-to-end with random action selection on both sides. This proves the Python adapter wraps the Node bridge correctly and is the Python-side anchor of the E2E gateway.

## Context

### Read (required before starting)

- `python/src/helperbot/infrastructure/adapters/headless_engine.py` (from 1-005)
- `node/test/e2e/_fixtures/deck-a.json`, `deck-b.json` (from 1-004) — reuse same decks
- `docs/tech-stack/pytest.md#engine-adapter-integration-tests-the-gateway--req-014-req-001`

### Write (every file that will change)

- `python/tests/integration/infrastructure/conftest.py` — pytest fixture `headless_engine` that yields a `HeadlessEngineAdapter` and tears it down in `finally`
- `python/tests/integration/infrastructure/test_headless_random_vs_random.py` — drives a random-vs-random game; parametrized over 5 seeds; asserts terminal `outcome` is `winner | loser` (legal end), no `GameAbortedError` raised, replay JSONL is captured for inspection
- `python/tests/integration/infrastructure/_helpers.py` — small Python `pick_random_action(legal_actions, rng)` mirroring the Node helper

### Depends on

- 1-004 (Node E2E and fixtures must exist)
- 1-005 (Python adapter)

## Acceptance Criteria

- [ ] Test runs in ≤ 90 seconds on a typical dev machine
- [ ] Test is deterministic per seed (seedable RNG)
- [ ] Test passes for all 5 parametrized seeds
- [ ] Engine subprocess is reaped after every test (CI uses a `pytest-finalizer` audit step to verify no orphan Node processes remain)
- [ ] Replay artifact for each seed is valid JSONL (asserted by the test, not just CI)

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure/test_headless_random_vs_random.py -v
```

Expected: all 5 parametrized cases pass; no warnings about resource leaks.

```bash
ps aux | grep -c '[h]elperbot-engine-bridge' | grep -q '^0$'
```

Expected: zero orphan bridge processes after the test run.

## Notes
