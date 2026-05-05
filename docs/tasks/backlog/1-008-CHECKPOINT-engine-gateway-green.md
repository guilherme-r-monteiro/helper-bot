---
id: 1-008
title: HUMAN CHECKPOINT — Engine adapter gateway is green
status: backlog
phase: 1
prd-ref: REQ-001, REQ-014, REQ-017
created: 2026-05-05
updated: 2026-05-05
---

## Objective

End-of-Phase-1 human-validation checkpoint. The developer confirms in person that the engine-adapter gateway works: a random-vs-random game runs end-to-end through both Node and Python paths, recycling works, and no orphan processes leak. This gates all subsequent ML work; if the engine adapter is wrong, *every* later phase produces garbage.

## Context

### Read (required before starting)

- All Phase 1 task files in `docs/tasks/completed/1-*.md`
- The replay artifacts from `node/test/e2e/_artifacts/` and any Python equivalents
- `docs/status.md`

### Write (every file that will change)

- `docs/tasks/completed/1-008-CHECKPOINT-engine-gateway-green.md` — append `## Sign-off` with date and any noted issues
- `docs/status.md` — bump phase to 2; `Resume Here` set to `Read docs/tasks/backlog/2-001-domain-types.md and begin Phase 2.`

### Depends on

- 1-001 .. 1-007

## Acceptance Criteria

- [ ] All Phase 1 tasks are in `docs/tasks/completed/`
- [ ] CI is green on the latest commit (Python integration tests, Node E2E test, both passing)
- [ ] Developer manually inspects one or more replay artifacts and confirms the action sequence "looks like KeyForge" — random or not, the move sequence should pass an eyeball reasonability test
- [ ] Developer confirms no orphan Node processes after a full local CI run: `ps aux | grep helperbot-engine-bridge`
- [ ] Developer confirms `git log --oneline` shows clean atomic commits per task
- [ ] Developer signs off in this file's `## Sign-off` section

## Verification

```bash
cd python && uv run pytest tests/integration/infrastructure -v && cd ../node && npx vitest run test/e2e && cd .. && ps aux | grep -c '[h]elperbot-engine-bridge'
```

Expected: all integration and E2E tests pass; orphan count is 0. Developer then edits this file's `## Sign-off`.

## Notes

**This is a human checkpoint** — the BUILD agent must not auto-mark this completed.
