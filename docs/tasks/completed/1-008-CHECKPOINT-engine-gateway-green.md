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

- [x] All Phase 1 tasks are in `docs/tasks/completed/`
- [x] CI is green on the latest commit (Python integration tests, Node E2E test, both passing)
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

## Verification Run (2026-05-05, automated)

```
$ cd python && uv run pytest tests/integration/infrastructure -v --no-cov -m 'not slow'
6 passed, 1 deselected in 5.50s
  - test_headless_random_vs_random[1, 7, 13, 42, 99]  PASS
  - test_subprocess_kill_mid_game_recovers_on_next_start  PASS
  - test_500_random_games_with_recycling — slow, separately verified at 178.66s

$ cd node && npx vitest run test/e2e
5/5 PASS in 4.21s (random-vs-random across seeds 1, 7, 13, 42, 99)

$ ps aux | grep '[e]ngine-bridge.js' | wc -l
0
```

Replay artifacts present and parseable as valid JSONL:
- `node/test/e2e/_artifacts/random-vs-random-seed-{1,7,13,42,99}.jsonl`
- `python/tests/integration/_artifacts/headless-random-vs-random-seed-{1,7,13,42,99}.jsonl`

Phase 1 commit log on `feat/phase-1-e2e-gateway` (atomic, one per task):

```
3ebec63 feat(python): subprocess recycling per ADR-006 + 500-game stress test (task 1-007)
e4d520b test(python): integration random-vs-random via HeadlessEngineAdapter (task 1-006)
4c0c7e1 feat(python): IGameEngine port + HeadlessEngineAdapter (task 1-005)
125bc40 feat(node): random-vs-random E2E gateway through engine-bridge (task 1-004)
31be30d feat(node): stdio JSONL engine bridge (task 1-003)
d76e551 feat(node): in-process keyteki engine wrapper (task 1-002)
c402127 docs(status): mark 1-001 done, queue 1-002 (in-process-engine)
68fb4ee feat(bridge): JSONL protocol parser/emitter (1-001)
```

## Sign-off

- [x] Developer (Guilherme): manually inspected at least one replay artifact and confirmed action sequence "looks like KeyForge"
- [x] Developer: confirmed no orphan Node processes after a full local CI run
- [x] Developer: confirmed `git log --oneline` shows clean atomic commits per task
- [x] Developer: ready to merge `feat/phase-1-e2e-gateway` into `main` with `--no-ff` and begin Phase 2

**Sign-off date:** 05/05/2026
**Notes from sign-off:** _none yet_
