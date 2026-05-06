---
id: 2-007
title: REQ-007 acceptance — card-coverage check command
status: active
phase: 2
prd-ref: REQ-007
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Ship `helperbot coverage-check` — a CLI subcommand that enumerates every CardId in the keyteki packs and asserts every one has a defined embedding entry in the loaded `state-encoder.json`. This is the concrete verification of REQ-007's acceptance criterion.

## Context

### Read (required before starting)

- `python/src/helperbot/domain/encoding/schema.py` (from 2-003) — `EncodingSchema` JSON round-trip
- `python/src/helperbot/__main__.py` (from 0-001) — current CLI entry point and dispatch surface
- `python/src/helperbot/scripts/build_state_encoder.py` (from 2-003) — builds the schema we will check against

### Write (every file that will change)

- `python/src/helperbot/infrastructure/cli/coverage_check.py` — argparse subcommand `coverage-check` taking `--schema-path` and `--packs-dir`; pure helper `find_uncovered_cards(schema_path, packs_dir) -> list[CardId]`; `run(argv)` returning the exit code; module is also runnable as `python -m helperbot.infrastructure.cli.coverage_check` for debugging
- `python/src/helperbot/__main__.py` — dispatch the `coverage-check` subcommand to `helperbot.infrastructure.cli.coverage_check.run`
- `python/tests/integration/infrastructure/test_coverage_check.py` — green path (freshly built schema covers every card), red path (drop one card from a copy of the schema, expect exit 1 with the missing CardId named on stdout), `find_uncovered_cards` returns a sorted unique list, and `FileNotFoundError` when `--packs-dir` does not exist

### Depends on

- 2-003: `EncodingSchema` and the `build_state_encoder.collect_card_ids` helper this CLI compares against
- 2-006: review of 2-006 must be unblocking for the policies-package coverage gate the CLI now feeds into

## Acceptance Criteria

- [ ] `uv run helperbot coverage-check --schema-path <freshly built> --packs-dir <packs>` exits 0 on the freshly built schema
- [ ] Removing one card from a copy of the schema causes exit 1 and the missing CardId is printed on stdout
- [ ] `find_uncovered_cards` returns a sorted, deduplicated `list[CardId]`
- [ ] Cards present in the schema that are NOT in the packs do NOT trigger this check (out of scope of REQ-007 — that is a schema-cleanliness concern, not a coverage concern)
- [ ] `helperbot.infrastructure.cli.coverage_check` is at 100% line and branch coverage (the project-wide gate now watches this module)

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure/test_coverage_check.py -v
```

Expected: 4 tests pass.

```bash
cd python && uv run python -m helperbot.scripts.build_state_encoder --out /tmp/__state-encoder.json && uv run helperbot coverage-check --schema-path /tmp/__state-encoder.json --packs-dir ../keyteki/keyteki-json-data/packs
```

Expected: schema build succeeds; CLI prints `coverage-check: OK …` and exits 0.

```bash
cd python && uv run pytest -m "not slow"
```

Expected: full non-slow suite passes; project-wide coverage gate (`--cov-fail-under=80`) holds, including the new `helperbot.infrastructure.cli` module.

## Notes

The original task spec assumed a Typer-based `helperbot_cli.py` created by a 0-001 stub. That stub was never created — the actual entry point is `helperbot.__main__:main` (argparse-style, matching the existing `build_state_encoder.py` script). I dispatched the subcommand from `__main__.py` rather than introducing Typer for one subcommand: zero new dependencies, consistent with the existing argparse style, easier to read.

The pack loader (`collect_pack_card_ids`) is intentionally inlined in `coverage_check.py` rather than imported from `helperbot.scripts.build_state_encoder` — `helperbot.scripts` is not part of the hexagonal layer contract, and infrastructure-layer file I/O belongs in the infrastructure module that consumes it.

## Review Failure

Reviewed 2026-05-05. Verification commands #1 and #2 passed. Verification command #3 (full non-slow suite) passed (170 passed, 99.86% project-wide coverage), BUT acceptance criterion #5 ("100% line and branch coverage on `helperbot.infrastructure.cli.coverage_check`") FAILED. The per-file report shows the module at 98% with one uncovered branch.

### Failing acceptance criterion

- AC #5: `helperbot.infrastructure.cli.coverage_check` is at 100% line and branch coverage.

### Failing command output (head)

```
$ cd python && uv run pytest -m "not slow"
...
Name                                                        Stmts   Miss Branch BrPart  Cover   Missing
-------------------------------------------------------------------------------------------------------
src/helperbot/infrastructure/cli/coverage_check.py             47      0     18      1    98%   21->19
```

### Failing command output (tail)

```
TOTAL                                                         523      0    192      1    99%
Required test coverage of 80% reached. Total coverage: 99.86%
====================== 170 passed, 2 deselected in 8.54s =======================
```

### Root cause

The missed branch `21->19` is the false-branch of `if isinstance(card_id, str) and card_id:` inside `collect_pack_card_ids` (line 21 in `coverage_check.py`). No test exercises a pack JSON whose `cards[].id` is missing, non-string, or empty, so the loop never skips an entry and the branch back to the `for` header is never taken.

### Fix direction

Add a unit/integration test against `collect_pack_card_ids` that points it at a temp packs dir containing a pack whose `cards` list includes at least one entry with a missing/non-string/empty `id` (e.g. `{"id": null}` or `{"id": ""}` or `{}`). After the test, the branch `21->19` should be hit and the per-file coverage should rise to 100%.
