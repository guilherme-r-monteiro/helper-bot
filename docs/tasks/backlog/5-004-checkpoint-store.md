---
id: 5-004
title: ICheckpointStore + DiskCheckpointStore
status: backlog
phase: 5
prd-ref: REQ-008, REQ-009
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Disk-backed checkpoint store implementing the contract from `pytorch.md` — every checkpoint includes the model state, optimizer state, step, config hash, git commit, and seed. Required by REQ-008 reproducibility.

## Context

### Read (required before starting)

- `docs/tech-stack/pytorch.md#model-checkpoint-contract`
- `docs/prd/full-prd.md#REQ-008`

### Write (every file that will change)

- `python/src/helperbot/application/ports/checkpoint_store.py` — `ICheckpointStore` Protocol
- `python/src/helperbot/infrastructure/adapters/disk_checkpoint_store.py` — concrete adapter; atomic save (`.tmp` + rename)
- `python/tests/integration/infrastructure/test_disk_checkpoint_store.py` — round-trip a tiny model + optimizer

### Depends on

- 5-001

## Acceptance Criteria

- [ ] Checkpoint dict contains all six required keys (per `pytorch.md`)
- [ ] Save is atomic
- [ ] Load enforces strict shape match (no `strict=False`)

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure/test_disk_checkpoint_store.py -v
```

Expected: tests pass.

## Notes
