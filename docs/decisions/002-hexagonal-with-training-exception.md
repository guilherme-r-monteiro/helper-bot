# ADR 002: Hexagonal layering with one pragmatic exception for the training inner loop

**Status**: Accepted
**Date**: 2026-05-05
**Deciders**: Guilherme, AI pair-programming partner

## Context

The PRD mandates hexagonal/DDD architecture (REQ-015). Strict hexagonal would mean every interaction with PyTorch (model, optimizer, autograd graph, tensor allocation) is either domain-pure (impossible — PyTorch is a framework) or behind a port interface. The latter is technically achievable but produces port surfaces with dozens of methods, every one trivial, and rewrites every PyTorch idiom into a custom abstraction. This is a known anti-pattern: ports for the sake of ports.

## Decision

The codebase follows hexagonal layering everywhere **except** the inner body of `TrainPolicy.execute`. Inside that one use case, PyTorch tensors, modules, optimizers, and autograd are used directly. Ports exist only at the boundaries that genuinely cross to external systems: `IGameEngine`, `IReplayStore`, `ICheckpointStore`, `IRunRecorder`, `IMetricsSink`. The `Policy` interface in domain remains pure (an abstract `select_action`), but its `NeuralPolicy` implementation in infrastructure is allowed to expose a PyTorch `nn.Module` as a typed property for the trainer to consume.

## Rationale

- Hexagonal pays off where there are multiple adapters of one port (engine has 3 adapters; replay has disk-backed + in-memory; metrics has JSONL + future TensorBoard). It does not pay off where there's exactly one implementation that is itself a foreign library.
- PyTorch's own idioms (autograd graphs, `.to(device)`, optimizer state) are stateful in ways that don't translate cleanly to a port surface. Wrapping them produces leaky abstractions that mislead tests and obscure where bugs live.
- The exception is *bounded* and *named*: it lives entirely inside `TrainPolicy.execute`. Anything that escapes that function is back behind a port (checkpoint save, metrics emit, episode evaluation).

## Consequences

### Positive
- `TrainPolicy.execute` reads as canonical PyTorch training code — a recognized form, easy to onboard contributors familiar with RL papers.
- The cost of changing PyTorch internal patterns is local to one function, not spread across a port hierarchy.
- Domain layer remains entirely PyTorch-free; the encoder schema crosses to Node as JSON, not as a Python object.

### Negative
- The trainer is harder to unit-test in isolation — but training correctness is more naturally verified via end-to-end smoke tests (does the network beat random after N steps?), which we already need.
- A junior contributor reading the codebase might infer "ports are optional" — this ADR exists in part to document that the exception is principled, not a pattern.

### Neutral
- The CI dependency-check (`import-linter`) enforces layer rules everywhere except inside `application/usecases/train_policy.py`, which is annotated as the named exception.

## Alternatives Considered

| Alternative | Pros | Cons | Why Rejected |
|---|---|---|---|
| Strict hexagonal (port everything) | Theoretical purity; fully-mockable trainer | Port surface bloats to 30+ methods; tests verify the wrapper, not the model | Ceremony for ceremony's sake; obscures real correctness questions |
| Drop hexagonal entirely | Simplicity | Engine, replay, checkpoint, metrics — all benefit from ports; we'd lose those benefits to fix one local pain | Throws out three layers of value to fix one |
| Use a higher-level training framework (PyTorch Lightning) | Built-in callbacks, structure | Adds a dependency we don't need; constrains us in self-play orchestration | Self-play loop is non-standard; Lightning gets in our way more than it helps |

## Implementation

- [ ] `python/src/helperbot/application/usecases/train_policy.py` is the single file with PyTorch imports allowed in `application/`
- [ ] `import-linter` config in `pyproject.toml` declares the explicit exception
- [ ] CI runs `lint-imports` and fails if any *other* file in `application/` imports from infrastructure or PyTorch

## Success Metrics

- Layer-violation count outside `train_policy.py`: zero (CI-enforced).
- Mean PR review comment count on `train_policy.py` regarding "should this be a port?": zero (the ADR is the answer).

## Review Date

Revisit if the `train_policy.py` file grows beyond ~400 lines (suggests it should be decomposed into multiple use cases) or if a second training loop variant (e.g. LLM-driven) is added, which would benefit from a shared abstraction.
