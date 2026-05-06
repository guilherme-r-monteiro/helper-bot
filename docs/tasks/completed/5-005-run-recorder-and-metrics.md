---
id: 5-005
title: IRunRecorder + IMetricsSink + disk adapters
status: review
phase: 5
prd-ref: REQ-008, REQ-009
created: 2026-05-05
updated: 2026-05-06
---

## Objective

Per-run record (config + git commit + seed + metrics + final summary) and the always-on JSONL metrics sink. Together these satisfy REQ-009 (versioned training pipeline).

## Context

### Read (required before starting)

- `docs/architecture/README.md#data-flow`
- `docs/prd/full-prd.md#52-training-run-records`

### Write (every file that will change)

- `python/src/helperbot/application/ports/run_recorder.py` — `IRunRecorder` Protocol
- `python/src/helperbot/application/ports/metrics_sink.py` — `IMetricsSink` Protocol
- `python/src/helperbot/infrastructure/adapters/disk_run_recorder.py` — writes `runs/<run-id>/{config.yaml, git-commit, seed, summary.json}`
- `python/src/helperbot/infrastructure/adapters/jsonl_metrics_sink.py` — appends JSONL line per emit; rotates when file > 100MB
- `python/tests/integration/infrastructure/test_run_recorder.py`, `test_metrics_sink.py`

### Depends on

- 2-001

## Acceptance Criteria

- [x] `start_run` returns a unique `run_id` and creates the directory
- [x] `record_metric` is non-blocking on the caller (buffered/async-write OK; no missed events)
- [x] `finalize` writes a summary JSON capturing total step count and final eval scores

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure/test_run_recorder.py tests/integration/infrastructure/test_metrics_sink.py -v --no-cov
cd python && uv run pytest -m "not slow"
cd python && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run lint-imports
```

Expected: all three invocations return exit code 0. The full-suite pytest covers the project-wide `--cov-fail-under=80` gate; the targeted run is the per-file smoke check.

## Notes

- Ports stay torch-free: `helperbot.application.ports.run_recorder` defines `RunMetadata`, `RunSummary`, and the `IRunRecorder` Protocol; `helperbot.application.ports.metrics_sink` defines `MetricEvent` and the `IMetricsSink` Protocol. Both dataclasses validate their fields at construction (non-int seed, empty git_commit, negative step, non-mapping fields, etc.).
- `DiskRunRecorder.start_run`: synthesises a default `run_id` (UTC ISO timestamp + 4-byte hex; e.g. `20260506T003012Z-9a4f1c8e`) when none is given; writes `git-commit`, `seed`, and a deterministic-key YAML `config.yaml` atomically (NamedTemporaryFile + os.replace). Refuses to clobber an existing run directory (`FileExistsError`). Path traversal blocked by `[A-Za-z0-9_-]+` regex on `run_id`.
- `DiskRunRecorder.finalize`: requires the run directory to exist; writes `summary.json` (sorted keys, indented) atomically with `total_steps`, `final_eval`, `extra`, plus a `finalized_at` UTC timestamp.
- `JsonlMetricsSink.emit`: thread-safe (single `threading.Lock`), one JSONL line per event, `flush()`-ed on every write so the underlying file system always sees the event before `emit` returns. The concurrent-writers test fires four threads emitting 50 events each (200 total) and verifies all lines parse as JSON. Bounded rotation: when the file exceeds `rotate_bytes` (default 100 MB), the active file is closed, renamed to `metrics.jsonl.N`, and a fresh handle opened. Re-entrant `close()` is idempotent. Acts as a context manager via `__enter__`/`__exit__`.
- Coverage: added `helperbot.infrastructure.adapters` to `--cov` targets and `[tool.coverage.run] source` so the recorder/sink and the existing engine adapters now contribute to the project-wide 80% gate.
- 26 integration tests cover the directory-and-artifacts contract for `start_run`, unique-id generation, explicit-id usage, clash detection, traversal rejection, summary round-trip with eval and finalised timestamp, missing-run-dir error, dataclass invariants, JSONL append-with-flush, close-after-use, rotation past byte threshold, concurrency-safety with four threads, and `MetricEvent`/`RunMetadata`/`RunSummary` validation.
- Verified locally: 417 non-slow tests pass; project coverage 94.93% (above the 80% gate; drop vs. prior 97% is from newly-tracked engine adapters whose existing tests already covered them ≥80%); ruff/format/mypy/lint-imports all green.
