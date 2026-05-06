---
id: 7-007
title: Node-side PUCT MCTS runner — JS implementation for live and local-lobby inference
status: backlog
phase: 7
prd-ref: REQ-004, REQ-019, REQ-021
created: 2026-05-06
updated: 2026-05-06
---

## Objective

Implement PUCT MCTS in JavaScript inside `node/` so the live and local-lobby bridges can run search-augmented strength tiers (`strong`, `expert`, `max`) using the exported ONNX network as prior+value. Per ADR-009, the play-time variant operates over determinizations and against a local mirror of the engine state. This task delivers the JS counterparts to `python/src/helperbot/infrastructure/policies/mcts/_search.py` (6-001) and `python/src/helperbot/infrastructure/policies/_determinization.py` (6-009), packaged so the Phase 7 bundle (7-001) can ship them.

## Context

### Read (required before starting)

- `docs/decisions/009-search-time-game-model.md` — search-time game model
- `python/src/helperbot/infrastructure/policies/mcts/_search.py` (from 6-001) — Python reference implementation
- `python/src/helperbot/infrastructure/policies/_determinization.py` (from 6-009) — sampler reference
- `python/src/helperbot/infrastructure/policies/mcts_policy_playtime.py` (from 6-009) — play-time MctsPolicy reference
- `node/src/inference/onnx-policy.js` — existing ONNX inference path the new code wraps

### Write (every file that will change)

- `node/src/inference/mcts/search.js` — PUCT search; `runSimulations({ root, n, priorFn, valueFn, expandFn, cPuct })` returning visit distribution; mirrors Python `_search.py`
- `node/src/inference/mcts/node.js` — `Node` / `Edge` types matching the Python module
- `node/src/inference/mcts/determinization.js` — sampler; given an observation history, returns a plausible hidden-state realization
- `node/src/inference/mcts/policy.js` — `PlayTimeMctsPolicy({ session, simulations, cPuct, ensembleSize })` wrapping the ONNX session as prior+value
- `node/src/inference/index.js` — exports `PlayTimeMctsPolicy` alongside the existing `OnnxPolicy`
- `node/tests/unit/mcts/search.test.js` — toy 2-action tree; MCTS converges to the optimal action with ≥ 100 simulations
- `node/tests/unit/mcts/determinization.test.js` — sampler is observation-consistent; deterministic under seed
- `node/tests/integration/mcts/parity.test.js` — given the same network weights, the same observation, and the same RNG seed, Python `PlayTimeMctsPolicy` and Node `PlayTimeMctsPolicy` produce visit distributions whose top-1 action matches in ≥ 95% of 100 trials

### Depends on

- 6-001, 6-002, 6-009, 1-003 (engine bridge for the JS-side `IDeterminizedEngineAccess` over the mirror)

## Acceptance Criteria

- [ ] Node search module has no dependency on Python — runnable from a stock `node` install with the bundle
- [ ] `cPuct` is configurable; `simulations` per call is configurable; `ensembleSize` is configurable
- [ ] Node-side `PlayTimeMctsPolicy` reads no opponent-hidden field from any observation it was given (parity with the Python non-cheating audit)
- [ ] Parity test: top-1 action matches Python implementation in ≥ 95% of seeded trials; visit-distribution L1 distance ≤ 0.10 on average
- [ ] No new third-party JS dependencies beyond the existing `onnxruntime-node` and stdlib (no `mathjs`, no MCTS package — implement from scratch to keep the bundle small)
- [ ] Bundle integration: `node/scripts/build-mcts-bundle.js` packages this code into the artifacts that `7-001`'s `ExportInferenceBundle` includes

## Verification

```bash
cd node && npm test -- mcts/search.test.js
```

Expected: passes.

```bash
cd node && npm test -- mcts/determinization.test.js
```

Expected: passes.

```bash
cd node && npm test -- mcts/parity.test.js
```

Expected: passes — Python ↔ Node parity confirmed.

```bash
cd node && node scripts/build-mcts-bundle.js --out /tmp/test-bundle && ls /tmp/test-bundle
```

Expected: directory contains the JS files referenced in 7-001's bundle manifest.

## Notes
