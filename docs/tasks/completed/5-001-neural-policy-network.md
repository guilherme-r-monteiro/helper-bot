---
id: 5-001
title: Neural policy/value network architecture
status: review
phase: 5
prd-ref: REQ-004
created: 2026-05-05
updated: 2026-05-06
---

## Objective

Define the PyTorch policy/value network: shared trunk that consumes the structured Observation, plus a policy head (logits over the legal-action set; pointer-network style) and a value head (scalar in [-1, 1]). Architecture is intentionally small at v1 — the goal is "trains on a single GPU"; size up only after Phase 6 metrics motivate it.

## Context

### Read (required before starting)

- `docs/architecture/README.md#observation-encoding`
- `docs/decisions/003-card-identity-encoding.md`
- `docs/tech-stack/pytorch.md`
- `python/src/helperbot/domain/encoding/observation.py` (from 2-004)

### Write (every file that will change)

- `python/src/helperbot/infrastructure/policies/_network.py` — `PolicyValueNet(nn.Module)` with embedding table sized from schema; trunk = small Transformer or MLP (start MLP; ADR if we switch); policy head = scoring over legal actions; value head = single scalar with `tanh`
- `python/tests/unit/infrastructure/policies/test_network.py` — forward pass on a fixed Observation produces correctly-shaped outputs; gradient flows through both heads; embeddings have requires_grad=True

### Depends on

- 2-003, 2-004

## Acceptance Criteria

- [x] Network is < 5M parameters at default config
- [x] Forward pass on a single Observation completes in ≤ 50ms on CPU (latency check; GPU is faster)
- [x] Both heads produce gradients on a backward pass
- [x] Random init is fully seedable

## Verification

```bash
cd python && uv run pytest tests/unit/infrastructure/policies/test_network.py -v --no-cov
cd python && uv run pytest -m "not slow"
cd python && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run lint-imports
```

Expected: all three invocations return exit code 0. The full-suite pytest covers the project-wide `--cov-fail-under=80` gate; the targeted run is the per-file smoke check.

## Notes

- Added `torch>=2.5.0` (CPU build) as a top-level dependency in `python/pyproject.toml`. The import-linter contract was extended to permit `helperbot.infrastructure.policies._network -> torch` since `_network.py` is the implementation detail of `neural_policy.py` and falls under the ADR-002 training-loop exception.
- `PolicyValueNet` design: shared MLP trunk over (mean-pooled per-zone card embeddings ⊕ scalar features ⊕ active-player flag); pointer-style policy head scoring each legal action via `query · action_key`; `tanh`-bounded scalar value head. Default config sits well under 5M params (vocab dim sized from `EncodingSchema.card_dim`).
- Action features for v1 are kept lightweight (kind, normalized card-vocab index, text hash, playable flag, location hash, payload size). 5-002 / 6-001 can widen this without changing the rest of the network.
- Verified locally: 20/20 unit tests pass on the targeted module; the full non-slow suite stays at 342 passed; project-wide coverage at 97.12% (above the 80% gate); ruff/format/mypy/lint-imports all green.
