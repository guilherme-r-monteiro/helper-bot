---
id: 6-006a
title: Network checkpoint distribution helper (symlink + atomic rename)
status: completed
phase: 6
prd-ref: REQ-004
created: 2026-05-08
updated: 2026-05-08
---

## Objective

Provide the file-ops primitive that the continuous interleaved loop (6-006) uses to publish trained network checkpoints to workers: `publish_network` writes a `.pt` and atomically updates `runs/<run-id>/current_network` (symlink), `read_current_network_path` resolves it. Carved out of 6-006 so the multiprocess orchestration in 6-006 stays focused on lifecycle and so this primitive is unit-tested in isolation.

## Context

### Read

- `docs/decisions/011-continuous-loop-orchestration.md#2-network-distribution-symlink--atomic-rename-inside-the-run-directory` — directory layout and atomic-rename contract

### Write (every file that will change)

- `python/src/helperbot/infrastructure/training/_network_distribution.py` — pure file-ops module
- `python/tests/unit/infrastructure/training/test_network_distribution.py` — round-trip, atomicity, missing-symlink

### Depends on

- ADR-011

## Acceptance Criteria

- [x] `publish_network(run_dir, *, step, state_dict, run_id)` writes `runs/<run-id>/checkpoints/<run-id>-step-<n:08>.pt` and atomically updates `runs/<run-id>/current_network` to point at it
- [x] The symlink target is **relative** to the run directory (so the run directory can be moved/zipped without breaking the link)
- [x] `read_current_network_path(run_dir)` returns `None` when no symlink exists, otherwise the resolved target Path
- [x] Crash mid-write does not leave a half-state visible: write to a temp file, then `os.replace` for the file, then create a temp symlink + `os.replace` for the symlink
- [x] Layer-rules contract updated to whitelist this module under the ADR-002 training-loop torch exception
- [x] No partial temp files remain after publish completes

## Verification

```bash
cd python && uv run pytest tests/unit/infrastructure/training/test_network_distribution.py -v
```

Expected: 8/8 pass.

## Implementation (2026-05-08)

- `_network_distribution.publish_network` accepts `state_dict: Mapping[str, torch.Tensor]`, writes via `torch.save` to a `tempfile.NamedTemporaryFile` in the same `checkpoints/` directory (same filesystem → atomic `os.replace`), then constructs the symlink at a temp name and `os.replace`s it to its final location. Both the file write and the symlink update are atomic with respect to crash.
- `read_current_network_path` handles both symlink and regular-file cases, resolving relative targets against the run-dir parent.
- 8 unit tests cover: symlink creation, target resolution, missing-link → None, atomic replace, tensor round-trip, negative-step rejection, no-temp-files-remaining, relative-target invariant.
- Layer rules: added `helperbot.infrastructure.training._network_distribution -> torch[.* ]` to the `pyproject.toml` import-linter ignore list (training-loop exception per ADR-002).

## Review (2026-05-08)

**Result:** PASS

- `pytest tests/unit/infrastructure/training/test_network_distribution.py -v` → 8/8 pass.
- `pytest tests/integration/test_layer_rules.py` → green after pyproject update.
- `pytest tests/ -q -m "not slow"` → 528 passed (520 + 8 new), coverage 89.76%.
- mypy + ruff clean.
