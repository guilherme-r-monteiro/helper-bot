# HelperBot — Task Plan

**Generated:** 2026-05-05
**Source:** `docs/prd/full-prd.md` (REQ-001..REQ-020), `docs/architecture/README.md`, ADRs 001..007.

---

## Execution model

- **Outside-in / E2E-first.** Phase 1 ships the engine-adapter integration test as the *first thing built*; everything in subsequent phases must keep that test green.
- **Atomic tasks.** Each task file is sized for a single focused agent invocation. Read-list is minimal; write-list is exact; verification is a runnable command.
- **Phase grouping.** Tasks within a phase share context (same files, same tech-stack refs) and run with no human approval required between them — they're CI/test-gated.
- **End-of-phase human checkpoint.** Each phase ends with a `*-CHECKPOINT.md` task whose verification is "the developer runs the demo command and signs off." A phase cannot transition to the next phase's first task until its checkpoint passes.

## Phases

| Phase | Theme | Tasks | Gateway |
|---|---|---|---|
| 0 | Foundations: toolchain, monorepo scaffold, CI | 0-001 .. 0-008 | CI green on empty scaffold |
| 1 | **E2E gateway**: engine adapter (headless) end-to-end | 1-001 .. 1-008 | `helperbot play headless --player-a random --player-b random` completes a real keyteki game |
| 2 | Domain layer + baseline policies | 2-001 .. 2-008 | Encoding schema reviewed; heuristic beats random in unit smoke |
| 3 | Replay system + viewer | 3-001 .. 3-005 | Eyeball a replayed game step-by-step |
| 4 | Evaluation harness | 4-001 .. 4-005 | REQ-005 met: heuristic ≥ 95% vs random over 200 games |
| 5 | Neural policy + minimal training (no MCTS) | 5-001 .. 5-008 | NeuralPolicy beats random after a smoke training run |
| 6 | MCTS + AlphaZero training loop | 6-001 .. 6-008 | Continuous interleaved self-play runs cleanly for ≥ 1 hour |
| 7 | ONNX export + Node inference | 7-001 .. 7-006 | Python ↔ Node parity within 1e-4 on fixed test state |
| 8 | Local-lobby integration | 8-001 .. 8-004 | Manual game in a browser against the bot |
| 9 | Live deployment | 9-001 .. 9-005 | Approved by keyteki maintainers; one live smoke game |
| 10 | Strength evaluation + release-candidate | 10-001 .. 10-006 | REQ-012, REQ-013, REQ-014 met |

## Dependency graph (high level)

```
Phase 0 ──┐
          ▼
       Phase 1 ──── Phase 2 ──┬─► Phase 3
                              ├─► Phase 4 ──► Phase 5 ──► Phase 6 ──► Phase 7 ──┬─► Phase 8 ──► Phase 9
                              └─►                                               └─►            └─► Phase 10
```

Phase 9 is gated by an external coordination step (keyteki maintainers); Phase 10 acceptance evals can run in parallel with Phase 9 once Phase 7 is complete.

## Per-task file format

Each task lives in `docs/tasks/backlog/{phase}-{NNN}-{slug}.md` and follows `~/.claude/templates/task.md`:

- Frontmatter: `id`, `title`, `status`, `phase`, `prd-ref`, `created`, `updated`.
- **Objective** — 2-3 sentences, names the system reason.
- **Context → Read** — *only* the files needed; section anchors when relevant.
- **Context → Write** — *every* file that will be created or modified.
- **Depends on** — explicit task IDs.
- **Acceptance Criteria** — testable, observable outcomes; no vague language.
- **Verification** — exact, runnable commands with expected output.

## Lifecycle

```
docs/tasks/backlog/   ← new tasks land here
docs/tasks/active/    ← one (or a few) at a time during BUILD
docs/tasks/review/    ← awaiting REVIEW agent verification
docs/tasks/completed/ ← passed verification
```

When BUILD mode starts a task, it `mv`s the file from `backlog/` to `active/`. When implementation is complete, it `mv`s to `review/` and spawns the REVIEW agent. On REVIEW pass, file moves to `completed/`. On REVIEW fail, a `## Review Failure` section is appended and the file moves back to `active/`.

## Skill mapping (which skills are invoked for which task class)

| Task class | Skill |
|---|---|
| Domain / application Python code | `everything-claude-code:tdd-workflow`, `python-patterns`, `python-testing` |
| PyTorch model / training code | `pytorch.md` ref + `tdd-workflow` |
| Node bridge code | `coding-standards`, `e2e-testing` |
| ONNX boundary code | `onnx.md` ref + parity tests |
| CI / build configuration | `deployment-patterns`, `update-config` |
| Architecture/ADR revisions | `everything-claude-code:plan` |

## When to invoke `/clavix:refine`

If a task in this plan turns out to be too coarse, too fine, or to depend on an unstated assumption, run `/clavix:refine` with the task ID. Refinement should preserve the dependency graph and PRD traceability.

## Reading order for a fresh agent

1. `docs/status.md` — what mode, what's active, what's next.
2. The task file in `docs/tasks/active/`.
3. The files listed in that task's **Context → Read** section. Stop there.
