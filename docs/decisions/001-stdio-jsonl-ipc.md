# ADR 001: Stdio JSONL framing for Python↔Node IPC

**Status**: Accepted
**Date**: 2026-05-05
**Deciders**: Guilherme (solo developer), AI pair-programming partner

## Context

The bot's training and orchestration logic lives in Python (PyTorch). The keyteki engine and the live-play inference runtime live in Node.js. Self-play, evaluation, and local-lobby integration all require Python to drive a Node-side game session — request a state, receive legal actions, submit an action, observe the next state. This crosses tens of thousands of times per training run. A reliable, debuggable, low-friction IPC mechanism is needed.

## Decision

Python spawns Node subprocesses (`engine-bridge.js`, `local-lobby-bridge.js`, `live-bridge.js`) and communicates with them via JSONL frames over stdin/stdout. One JSON object per line, both directions. Stderr is reserved for Node-side logs.

## Rationale

- Zero port management — no localhost ports to allocate, no firewall surface, no flaky bind-time-races in tests.
- Trivially debuggable: `tee` either side of the pipe to inspect the protocol live.
- One mechanism for all three integration modes: the same Python adapter shape (subprocess + JSONL) works for headless, local-lobby, and live; only the Node entry point and credentials differ.
- Subprocess lifetime is bound to the Python process — no leaks if Python crashes.
- No additional dependencies (no gRPC compiler, no IDL).

## Consequences

### Positive
- Fastest path to a working engine adapter (REQ-001 acceptance is reachable in phase 1).
- Test fixtures cleanly tear down the subprocess on test failure.
- The protocol is human-readable and version-control diff-friendly when captured in replay logs.

### Negative
- Per-action JSON serialization has overhead (microseconds in practice; negligible because MCTS dominates wall-clock at hundreds of network forward passes per move).
- Stdio is sequential — concurrent in-flight requests on the same subprocess are not supported. We sidestep this by running multiple subprocesses for parallel self-play workers.

### Neutral
- Protocol versioning is by JSON `protocol_version` field; bumps are explicit.
- Backpressure is handled by Python reading at its own pace; Node must buffer or block on `process.stdout.write()` returning `false`.

## Alternatives Considered

| Alternative | Pros | Cons | Why Rejected |
|---|---|---|---|
| gRPC | Strongly-typed schemas, streaming RPC, multi-language ergonomics | Heavy build setup; protoc; container/network surface; overkill for one Python ↔ one Node | Disproportionate complexity for a single-process boundary |
| WebSocket on localhost | Reasonable for multi-host scaling | Port allocation, firewall, connection setup races, async test teardown complexity | We never need multi-host and these costs are real |
| Shared memory (mmap) | Lowest latency in principle | Manual serialization; cross-platform pain (macOS named-shm vs Linux); premature optimization | Latency is not the bottleneck — MCTS forward passes are |
| HTTP REST | Familiar | Per-request connection overhead; not duplex | Same issues as WebSocket, plus per-request overhead |

## Implementation

- [ ] `node/src/bridge/protocol.js` defines frame parsing + emission with a `protocol_version` field
- [ ] `python/src/helperbot/infrastructure/adapters/headless_engine.py` spawns Node subprocess, writes/reads JSONL
- [ ] Test: kill the Python process mid-game; verify Node subprocess dies (no orphans)
- [ ] Test: protocol-version mismatch produces a clear startup error

## Success Metrics

- Engine-adapter round-trip per action ≤ 5ms p95 measured in production self-play.
- Zero orphaned Node processes after CI runs (verified by post-test `ps` audit in CI).

## Review Date

Revisit if engine-adapter overhead exceeds 5ms p95 OR if a multi-host training topology is added (which would supersede this ADR).
