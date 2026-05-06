# ADR 008: REQ-008 reproducibility tolerance band

**Status**: Accepted
**Date**: 2026-05-06
**Deciders**: Guilherme, AI pair-programming partner

## Context

REQ-008 commits HelperBot to "given the same seed and same git revision, two training runs converge on equivalent behaviour." We have to define what "equivalent" means in numerical terms before we can write a passing acceptance test. The naive interpretation is bit-for-bit identical model weights and identical evaluation results. That is not realistic for any non-trivial PyTorch training run because:

- CUDA kernels are non-deterministic by default (atomicAdd ordering on the GPU). Setting `torch.backends.cudnn.deterministic = True` and `torch.backends.cudnn.benchmark = False` removes most kernel-level non-determinism but not all.
- Even on CPU, BLAS thread schedulers (OpenMP / MKL) can reorder reductions across runs.
- Tensor printing, file timestamps, and process-local entropy mean that direct bit-equality of checkpoint files is essentially impossible without explicit serialisation contracts.
- Evaluation against a stochastic opponent (`RandomPolicy` seeded from the same seed) is itself a distribution; equal weights would still produce slightly different win-rates if any reduction order differs.

We need a tolerance band that captures "the run is the same to the level of fidelity we care about" without being so strict that ordinary numerical drift fails the test, nor so loose that the gate is meaningless.

## Decision

REQ-008 acceptance is a **2 percentage-point** tolerance on win-rate-vs-random measured over **200 games** between two same-seed runs of the smoke configuration. The acceptance test (`python/tests/e2e/test_reproducibility.py`) runs `helperbot train --seed 42` twice (with `seed_everything(seed)` already wired into the use case), evaluates each resulting checkpoint against the `RandomPolicy` over 200 games, and asserts `abs(win_rate_a - win_rate_b) <= 0.02`. On failure the message names both run IDs, both checkpoint paths, and the observed delta.

## Rationale

- Two percentage points is the 95% confidence-interval width of a 200-game eval at typical win-rates (Wilson interval at 200 trials is ≈ ±7pp, so 2pp is well inside one CI step) — i.e. inside the noise floor of the measurement itself, so passing the gate is a real signal that the runs are equivalent and not just that the test is permissive.
- 200 games is the same scale as the REQ-005 acceptance run (`evaluations/req-005-heuristic-vs-random/`), so we already know it completes in roughly a minute on the smoke network and can be wrapped into a `slow`-marked CI gate without burning the build budget.
- A bit-equality contract would force us to write a custom serialiser for the model state dict (sorted parameter keys, deterministic tensor → bytes encoding) that would not catch behavioural drift; behavioural equivalence is what REQ-008 is actually about.
- Numerical drift across CUDA versions / BLAS thread counts is a real, well-documented phenomenon. Production AlphaZero-lineage projects (KataGo, OpenSpiel) have encountered this exactly and ship explicit tolerances rather than bit-equality assertions.

## Consequences

### Positive
- Test gate matches the thing REQ-008 actually promises: the training pipeline is deterministic enough that a same-seed re-run reproduces the same agent behaviour.
- Non-flaky on CI runners with different CPU thread counts or BLAS implementations.
- Cheap to run (~2 minutes wall-clock on the smoke config).

### Negative
- Does not catch silent drift below 2pp. A bug that introduces a small-but-real source of randomness (e.g. an unseeded NumPy call somewhere in the data pipeline) could pass the gate. We accept this; the eval-against-best-known-checkpoint regression test in Phase 6 is the safety net for behavioural drift.
- The 2pp number is a calibration choice. If we change the smoke config materially (different network capacity, different number of self-play games), the noise floor shifts and the tolerance may need re-calibrating. Captured as a "Review when..." trigger below.

### Neutral
- The reproducibility test is `slow`-marked and skipped when `node` is unavailable — same convention as the smoke training test from 5-006.

## Alternatives Considered

| Alternative | Pros | Cons | Why Rejected |
|---|---|---|---|
| Bit-equality of saved `state_dict` | Catches every form of drift | Impossible in practice with CUDA / threaded BLAS; would require freezing kernel implementations across PyTorch versions | Would block all upgrades and is mechanically infeasible |
| Equality of forward-pass logits on a fixed observation | Cheaper to run than 200-game eval; targets the network directly | Sensitive to the same kernel-level non-determinism we already accept; doesn't capture training-loop convergence behaviour | Doesn't actually test what REQ-008 promises |
| Tighter band (≤ 1pp over 500 games) | Stronger guarantee | Doubles wall-clock cost; still inside the same statistical regime; marginal additional signal | Cost not justified for a per-CI gate |
| Looser band (≤ 5pp over 100 games) | Cheapest | Gate is no longer meaningful — one bad self-play game tilts the result | Defeats the purpose |

## Implementation

- [x] `python/tests/e2e/test_reproducibility.py` runs `helperbot train` twice with `--seed 42`, evaluates each checkpoint against `RandomPolicy` over 200 games, asserts ≤ 2pp delta. Marked `slow` and skipped when `node` is not on PATH (CI-only path).
- [x] Failure message includes both run IDs, both checkpoint paths, observed win rates, and the delta — operator can debug without re-running the test.
- [x] Index entry added to `docs/decisions/index.md`.

## Success Metrics

- The reproducibility test runs green on the CI runner that owns the slow-test gate. A red run names both runs and the delta so the on-call can decide whether to re-calibrate the tolerance or chase a real source of drift.

## Review Date

Revisit when (a) the smoke config changes materially (network size, game count), (b) we observe ≥ 1 false-positive failure on the CI gate that turns out to be benign drift, or (c) we move the training loop off CPU-only.
