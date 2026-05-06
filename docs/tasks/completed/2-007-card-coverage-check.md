---
id: 2-007
title: REQ-007 acceptance — card-coverage check command
status: completed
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
- `python/tests/integration/infrastructure/test_coverage_check.py` — green path (freshly built schema covers every card), red path (drop one card from a copy of the schema, expect exit 1 with the missing CardId named on stdout), `find_uncovered_cards` returns a sorted unique list, `FileNotFoundError` when `--packs-dir` does not exist, and `collect_pack_card_ids` skips malformed entries (missing / non-string / empty `id`)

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

Expected: 5 tests pass.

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

## Resolved Review Failure (2026-05-05)

First REVIEW pass: AC #5 failed at 98% coverage on `coverage_check.py` — branch `21->19` (`if isinstance(card_id, str) and card_id:` False) was never exercised because no test fed the loader a pack with malformed `id` entries.

Resolution: added `test_collect_pack_card_ids_skips_malformed_entries` exercising a synthetic pack with `id=""`, `id=None`, missing-`id`, and `id=42` entries — confirms only valid string ids survive. Per-file coverage now 100% lines + 100% branches. Project-wide coverage rose to 100% on tracked modules.
