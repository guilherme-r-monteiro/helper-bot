---
id: 5-001
title: Neural policy/value network architecture
status: backlog
phase: 5
prd-ref: REQ-004
created: 2026-05-05
updated: 2026-05-05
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

- [ ] Network is < 5M parameters at default config
- [ ] Forward pass on a single Observation completes in ≤ 50ms on CPU (latency check; GPU is faster)
- [ ] Both heads produce gradients on a backward pass
- [ ] Random init is fully seedable

## Verification

```bash
cd python && uv run pytest tests/unit/infrastructure/policies/test_network.py -v
```

Expected: tests pass.

## Notes
