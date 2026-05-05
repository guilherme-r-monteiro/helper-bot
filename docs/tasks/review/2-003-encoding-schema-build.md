---
id: 2-003
title: EncodingSchema build script — vocabulary from keyteki card data
status: backlog
phase: 2
prd-ref: REQ-007
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Build the deterministic vocabulary file `state-encoder.json` from `keyteki/keyteki-json-data/packs/*.json` per ADR-003. This artifact is the single source of truth for card-identity encoding, consumed by both Python (training) and Node (inference). REQ-007 acceptance hinges on this.

## Context

### Read (required before starting)

- `docs/decisions/003-card-identity-encoding.md`
- `docs/tech-stack/keyteki.md#card-data`
- `docs/prd/full-prd.md#REQ-007`

### Write (every file that will change)

- `python/src/helperbot/domain/encoding/schema.py` — `EncodingSchema` frozen dataclass: `card_vocabulary: tuple[CardId, ...]`, `card_dim: int`, `feature_layout: FeatureLayout`; `to_json()` / `from_json()` round-trip
- `python/src/helperbot/domain/encoding/_card_id.py` — `CardId` newtype (branded `str`)
- `python/scripts/build_state_encoder.py` — script: reads `keyteki/keyteki-json-data/packs/*.json`, sorts CardIds deterministically, emits `state-encoder.json` to a configurable path; default `python/src/helperbot/data/state-encoder.json`
- `python/tests/unit/domain/encoding/test_schema.py` — round-trip JSON; assert order is deterministic across runs

### Depends on

- 2-001
- 0-003 (keyteki submodule pinned)

## Acceptance Criteria

- [ ] `python -m helperbot.scripts.build_state_encoder` produces a valid JSON file
- [ ] Running the script twice on the same keyteki revision produces byte-identical output
- [ ] Schema includes every CardId in every JSON pack file under `keyteki/keyteki-json-data/packs/`
- [ ] Loading the schema with `from_json` then re-emitting with `to_json` is a fixed point (lossless round-trip)
- [ ] No file in `domain/encoding/` imports PyTorch or numpy

## Verification

```bash
cd python && uv run python -m helperbot.scripts.build_state_encoder --out /tmp/schema-a.json && uv run python -m helperbot.scripts.build_state_encoder --out /tmp/schema-b.json && diff /tmp/schema-a.json /tmp/schema-b.json && uv run pytest tests/unit/domain/encoding -v
```

Expected: diff is empty; tests pass.

## Notes
