---
id: 2-008
title: HUMAN CHECKPOINT — Domain layer reviewed before model architecture
status: backlog
phase: 2
prd-ref: REQ-015, REQ-007
created: 2026-05-05
updated: 2026-05-05
---

## Objective

End-of-Phase-2 human-validation checkpoint. Domain types, encoding schema, and baseline policies are the *vocabulary* every later layer speaks. Once the neural-network architecture lands in Phase 5, changing the encoding schema becomes expensive. The developer reviews the schema and feature layout before committing to a model.

## Context

### Read (required before starting)

- All Phase 2 task files in `docs/tasks/completed/2-*.md`
- The generated `state-encoder.json`
- `docs/decisions/003-card-identity-encoding.md`

### Write (every file that will change)

- `docs/tasks/completed/2-008-CHECKPOINT-domain-layer-reviewed.md` — append `## Sign-off` with date and any noted issues
- `docs/status.md` — phase to 3; resume at `2-008` checkpoint completion or jump to Phase 4 if developer prioritizes evaluation harness first

### Depends on

- 2-001 .. 2-007

## Acceptance Criteria

- [ ] Developer reviews `state-encoder.json` and confirms the feature layout makes sense (or files refinement tasks)
- [ ] Developer reviews `domain/encoding/encoder.py` for completeness
- [ ] Developer manually inspects HeuristicPolicy code for KeyForge correctness
- [ ] CI is green on latest commit
- [ ] Coverage on domain layer is 100%
- [ ] Developer signs off in this file's `## Sign-off` section

## Verification

```bash
cd python && uv run pytest tests/unit/domain --cov=helperbot.domain --cov-report=term-missing --cov-fail-under=100
```

Expected: domain coverage = 100%; tests pass. Developer then signs off.

## Notes

**This is a human checkpoint** — the BUILD agent must not auto-mark this completed.
