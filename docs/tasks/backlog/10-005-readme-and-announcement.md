---
id: 10-005
title: Final README + project announcement draft
status: backlog
phase: 10
prd-ref: REQ-015
created: 2026-05-05
updated: 2026-05-05
---

## Objective

Replace the bootstrap README with a polished v1 README that any newcomer can read top-to-bottom and understand what HelperBot is, what it can do, how to play against it, and how to train your own. Plus a draft announcement for the keyteki Discord (the user's stated sharing channel).

## Context

### Read (required before starting)

- `docs/prd/full-prd.md`
- `docs/architecture/README.md`
- `releases/v0.1.0/README.md` (from 10-004)
- All ADRs

### Write (every file that will change)

- `README.md` (replacing the Phase 0 bootstrap version) — sections: what + why; play against the bot (browser); train your own (CLI quickstart); architecture overview (link to docs); acceptance evaluations; contributing
- `docs/announcements/v0.1.0-discord-draft.md` — short announcement post for keyteki #development with a link to the live bot's hours and the repo

### Depends on

- 10-004

## Acceptance Criteria

- [ ] README is ≤ 200 lines (concise; depth lives in `docs/`)
- [ ] All claims in the README are linked to the corresponding `docs/` page or evaluation report
- [ ] Discord announcement draft is reviewed by the developer for tone before posting

## Verification

```bash
wc -l README.md
```

Expected: line count ≤ 200.

## Notes
