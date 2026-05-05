---
id: 2-007
title: REQ-007 acceptance — card-coverage check command
status: backlog
phase: 2
prd-ref: REQ-007
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Ship `helperbot coverage-check` — a CLI subcommand that enumerates every CardId in the keyteki packs and asserts every one has a defined embedding entry in the loaded `state-encoder.json`. This is the concrete verification of REQ-007's acceptance criterion.

## Context

### Read (required before starting)

- `python/src/helperbot/domain/encoding/schema.py` (from 2-003)
- `python/src/helperbot/infrastructure/cli/helperbot_cli.py` (created in 0-001 stub; extended here)

### Write (every file that will change)

- `python/src/helperbot/infrastructure/cli/coverage_check.py` — Typer subcommand `coverage-check` taking `--schema-path` and `--packs-dir`; prints summary and exits 0 if covered, 1 + missing-list if not
- `python/src/helperbot/infrastructure/cli/helperbot_cli.py` — register the subcommand
- `python/tests/integration/infrastructure/test_coverage_check.py` — invoke the CLI via Typer's test runner; assert green path; assert red path (delete one card from a temp schema, expect non-zero exit + named missing card)

### Depends on

- 2-003, 2-006

## Acceptance Criteria

- [ ] `uv run helperbot coverage-check` exits 0 on the freshly built schema
- [ ] Removing one card from a copy of the schema causes a non-zero exit and the missing CardId is printed
- [ ] No false positives (i.e. cards in the schema that aren't in the packs do NOT trigger this check — that's a separate cleanliness concern, not REQ-007)

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure/test_coverage_check.py -v && uv run helperbot coverage-check
```

Expected: tests pass; CLI exits 0.

## Notes
