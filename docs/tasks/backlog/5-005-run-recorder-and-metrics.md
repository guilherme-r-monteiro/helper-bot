---
id: 5-005
title: IRunRecorder + IMetricsSink + disk adapters
status: backlog
phase: 5
prd-ref: REQ-008, REQ-009
created: 2026-05-05
updated: 2026-05-05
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

- [ ] `start_run` returns a unique `run_id` and creates the directory
- [ ] `record_metric` is non-blocking on the caller (buffered/async-write OK; no missed events)
- [ ] `finalize` writes a summary JSON capturing total step count and final eval scores

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure/test_run_recorder.py tests/integration/infrastructure/test_metrics_sink.py -v
```

Expected: tests pass.

## Notes
