# A-T07: docs for increment A

Status: ready
Tier: haiku
Labels: docs
Depends on: all A units
Branch: `p2/register-web-t07` (worktree `/home/user/wt/web-t07`) | review: lite

## Goal
`packages/tl-web/README.md` (pages table, the act rows, deep links), `docs/runbooks/web-client.md` (a text link: sign in or tap "Already
signed in?"; today; phone) and the AGENTS.md web row name what A added. Write only what the merged code does.

## Context (read these, nothing else)
- the A specs in `docs/tickets/P2-WEB/`, the two files above, the merged diff `git diff <base> -- packages/tl-web`

## Allowed paths
- `packages/tl-web/README.md`, `docs/runbooks/web-client.md`, `AGENTS.md` (web row only), `docs/reports/P2-WEB/A-T07.md`

## Acceptance
```
just check
```
## Tests to add
None.

## Escalation triggers
- The code differs from a spec: report it, document the code.
