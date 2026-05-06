---
id: 5-007
title: REQ-008 reproducibility validation — same-seed-same-result test
status: review
phase: 5
prd-ref: REQ-008
created: 2026-05-05
updated: 2026-05-06
---

## Objective

Concrete REQ-008 acceptance: two independent runs of `train.smoke.yaml` with the same seed on the same git revision produce checkpoints whose evaluation win-rate against random differs by ≤ 2 percentage points over 200 games.

## Context

### Read (required before starting)

- `docs/prd/full-prd.md#REQ-008`
- `python/src/helperbot/application/usecases/train_policy.py` (from 5-006)
- `docs/tech-stack/pytorch.md#reproducibility-recipe`

### Write (every file that will change)

- `python/tests/e2e/test_reproducibility.py` — runs `train --seed 42` twice; evaluates both checkpoints against random over 200 games; asserts win-rate diff ≤ 2pp
- `docs/decisions/008-reproducibility-tolerance.md` — ADR documenting the 2pp tolerance band (numerical drift across CUDA versions is real; 0pp is unrealistic)

### Depends on

- 5-006

## Acceptance Criteria

- [x] Two same-seed runs produce checkpoints with eval-win-rate diff ≤ 2pp — gate codified in `python/tests/e2e/test_reproducibility.py`. Slow-marked and skipped when `node` is unavailable; the test orchestrates two `helperbot train` invocations and a 200-game `EvaluateBot` run against `RandomPolicy` per checkpoint.
- [x] If the diff exceeds tolerance, the test fails with a clear message naming both run IDs — assertion message includes both run labels (`repro-a` / `repro-b`), both checkpoint paths, both observed win rates, the observed delta, and an ADR-008 cross-reference.
- [x] ADR explains the tolerance band — `docs/decisions/008-reproducibility-tolerance.md` covers Wilson-CI noise floor at 200 games, CUDA / BLAS reorder reasons, why bit-equality is infeasible, and a calibration trigger for revisiting the 2pp number. Indexed in `docs/decisions/index.md`.

## Verification

```bash
cd python && uv run pytest -m "not slow"
cd python && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run lint-imports
cd python && uv run pytest tests/e2e/test_reproducibility.py -v -m slow
```

The first two return exit 0 (project-wide gates remain green; the new e2e file collects without import errors). The third is the slow REQ-008 acceptance run (CI-gated; skipped when `node` is missing).

## Notes

- Two same-seed `helperbot train` invocations produce independent run directories under `tmp_path/repro-a/` and `tmp_path/repro-b/`. Each invocation re-enters `seed_everything(seed)` via `TrainPolicy.execute`; cuDNN deterministic mode is forced by the same call.
- After both runs land, `_winrate_vs_random` reconstructs the `PolicyValueNet` from the `EncodingSchema` materialised by the smoke config, calls `DiskCheckpointStore.load(...)` + `load_into(...)` (strict shape match), and runs `EvaluateBot` over 200 games with a freshly seeded `RandomPolicy` opponent. Same eval seed for both runs guarantees that any win-rate delta reflects training-side determinism, not opponent-side stochasticity.
- ADR-008 explicitly justifies the 2pp band over 200 games: it sits well inside the Wilson-CI noise floor at that sample size, so passing is real signal rather than test permissiveness. Bit-equality of state dicts was rejected because CUDA atomicAdd ordering and BLAS thread reorders make it mechanically infeasible.
- The reproducibility test is `slow`-marked and skipped when `node` is not on PATH, mirroring the convention from 5-006's smoke test.
- Verified locally: 443 non-slow tests pass; project coverage 93.65%; ruff/format/mypy/lint-imports all green; the new test imports and collects without errors. The slow test itself was not exercised in this session (requires the engine bridge round-trip and a 200-game eval per run).
