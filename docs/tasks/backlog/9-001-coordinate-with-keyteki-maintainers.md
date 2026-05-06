---
id: 9-001
title: HUMAN TASK — Coordinate live-deployment with keyteki maintainers
status: backlog
phase: 9
prd-ref: REQ-003
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Reach out to the keyteki maintainers via the official Discord (`#development` channel) to confirm whether running HelperBot against thecrucible.online is welcome, what guidelines apply (rate, bot-account labeling, hours, etc.), and on what conditions. This is the gating step for Phase 9; no live deployment proceeds without their explicit OK.

## Context

### Read (required before starting)

- `keyteki/README.md` — Discord link
- `docs/decisions/007-monorepo-structure.md` — ADR mentioning coordination
- `docs/prd/full-prd.md#REQ-003`
- `docs/tech-stack/keyteki.md#coordination-requirement`

### Write (every file that will change)

- `docs/runbooks/live-deployment-approval.md` — record of the conversation, agreements, and any ongoing constraints
- `docs/decisions/010-live-deployment-policy.md` — ADR formalizing the agreed-upon constraints (rate limits, bot-account naming, allowed hours, escalation contact). (Number was bumped from 009 to 010 because ADR-009 was assigned to the search-time game model on 2026-05-06.)

### Depends on

- None (this is a human-only outreach task; can begin in parallel with technical tasks earlier in Phase 9)

## Acceptance Criteria

- [ ] Maintainers have given an explicit go-ahead OR explicit redirection (e.g. "use our test server only")
- [ ] Constraints are documented in the runbook and ADR
- [ ] If maintainers decline, REQ-003 is renegotiated in `/clavix:refine` and Phase 9 may be deferred or removed; the rest of v1 still ships

## Verification

Manual — the verification is a Discord exchange with a confirmed reply.

## Notes

**Human task.** Do not attempt automated outreach. Real conversation with real maintainers; they're a real community.
