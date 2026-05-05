---
id: 2-004
title: State encoder — game state to feature dict
status: backlog
phase: 2
prd-ref: REQ-007
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Implement the function that consumes a `GameState` (engine view) plus a loaded `EncodingSchema` and produces an `Observation` (a structured dict of integer/float feature arrays). This is pure logic; tensor materialization is a separate concern handled in infrastructure.

## Context

### Read (required before starting)

- `python/src/helperbot/domain/encoding/schema.py` (from 2-003)
- `python/src/helperbot/domain/state.py` (from 2-001)
- `docs/architecture/README.md#observation-encoding` (from sequential-thinking design notes)

### Write (every file that will change)

- `python/src/helperbot/domain/encoding/encoder.py` — `encode(state, schema) -> Observation`; raises `EncoderUnknownCardError` if any card in the state is missing from the schema
- `python/src/helperbot/domain/encoding/observation.py` — `Observation` dataclass (frozen) with hand/deck/discard/archives/play/global feature fields
- `python/tests/unit/domain/encoding/test_encoder.py` — golden-test: a fixed mock GameState produces a stable Observation; missing-card scenario raises with the offending CardId in the message

### Depends on

- 2-001, 2-003

## Acceptance Criteria

- [ ] Encoder is pure: no I/O, no random, no PyTorch import
- [ ] Encoding the same state twice produces equal Observations (`==`)
- [ ] Missing-card error message names the missing CardId
- [ ] Coverage on `domain/encoding/` is 100% after this task

## Verification

```bash
cd python && uv run pytest tests/unit/domain/encoding/test_encoder.py -v --cov=helperbot.domain.encoding --cov-report=term-missing
```

Expected: tests pass; coverage 100%.

## Notes
