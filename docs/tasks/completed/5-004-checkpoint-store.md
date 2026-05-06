---
id: 5-004
title: ICheckpointStore + DiskCheckpointStore
status: review
phase: 5
prd-ref: REQ-008, REQ-009
created: 2026-05-05
updated: 2026-05-06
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

- [x] Checkpoint dict contains all six required keys (per `pytorch.md`)
- [x] Save is atomic
- [x] Load enforces strict shape match (no `strict=False`)

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure/test_disk_checkpoint_store.py -v --no-cov
cd python && uv run pytest -m "not slow"
cd python && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run lint-imports
```

Expected: all three invocations return exit code 0. The full-suite pytest covers the project-wide `--cov-fail-under=80` gate; the targeted run is the per-file smoke check.

## Notes

- Port: `helperbot.application.ports.checkpoint_store` defines the immutable `Checkpoint` dataclass holding all six required keys (`step`, `model_state_dict`, `optimizer_state_dict`, `config_hash`, `git_commit`, `seed`) plus the `ICheckpointStore` Protocol (`save`, `load`, `list`, `path_for`). The port stays torch-free; `model_state_dict` and `optimizer_state_dict` are typed as `Mapping[str, Any]`. `Checkpoint.__post_init__` rejects negative steps, empty config hash / git commit, non-mapping state dicts, and non-int seeds.
- Adapter: `helperbot.infrastructure.adapters.disk_checkpoint_store.DiskCheckpointStore` writes via `NamedTemporaryFile` + `os.replace` (same atomic pattern as `DiskEvaluationStore` / `ReplayBuffer`). `path_for` validates checkpoint IDs against `[A-Za-z0-9_-]+` to block path traversal. `list()` enumerates IDs by globbing `*.pt` and filtering to the same regex (so non-checkpoint files in the directory are ignored). `load` rejects non-dict payloads and missing required keys before reconstructing the `Checkpoint`.
- Strict shape match: `load_into(checkpoint, *, model, optimizer=None)` calls `model.load_state_dict(..., strict=True)` — no `strict=False`. Shape mismatches surface as `RuntimeError`.
- Import-linter contract extended to permit `helperbot.infrastructure.adapters.disk_checkpoint_store -> torch` (scoped to that single module) per ADR-002.
- 15 integration tests cover protocol conformance, full six-field round-trip, `load_into` restoring model + optimizer state across networks initialized with different seeds, `RuntimeError` on shape mismatch, atomic-write cleanup, listing filtering, ID-validation rejections (path traversal, empty, spaces), missing-file `FileNotFoundError`, and `Checkpoint` invariants.
- Verified locally: 391 non-slow tests pass; project coverage 97.44%; ruff/format/mypy/lint-imports all green.
