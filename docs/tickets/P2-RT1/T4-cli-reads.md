# P2-RT1-T4 — `tl traveler` and `tl assign` read groups

Status: staged (r1 2026-12-15; the section 6 check runs in the round that dispatches it, once its interface is in the tree)
Tier: haiku
Kind: ticket
Review: lite
Labels: cli
Depends on: S4 merged
Branch: `p2/rt1-t4-cli-reads`
Worktree: `/home/user/wt/rt1-t4`

## Haiku-ability check (`01-tiers.md` section 6), r1 pre-check
Items 2 (interfaces in the repo) and 3 (a test or acceptance commands) are open until the pieces named under *Depends on* merge; item 6 holds only if no new interface is needed. The dispatching round pastes the interfaces verbatim, commits the provided test or stub, and marks this file `ready`. Until then it is not dispatched.

## Goal
`tl traveler list|show` and `tl assign list|show|today` print the read layer in plain text under the TUI and CLI display standards (property: value lines, no ids, the terminal's `display_target` for the database). Read only: no write verb. A hidden record prints the one not-found text.

## Interfaces
Pasted at the check: the S4 view signatures; `tl_cli.punch` as the model of a read group (target, viewer, output helpers); the `ModuleSpec.cli_groups` hook values.

## Context (read these, nothing else; at most 6 files besides AGENTS.md and the ticket)
`packages/tl-cli/src/tl_cli/{punch.py,punch_read.py}`, one CLI test, the S4 report, `.claude/skills/tui-layout/SKILL.md` (display rules).

## Allowed paths
`packages/tl-cli/src/tl_cli/traveler.py`, `assign.py` (create), the `cli_groups` line in each module's `module.py`, `packages/tl-cli/tests/test_traveler_cli.py`, `test_assign_cli.py` (create, with the walk row), `docs/reports/P2-RT1/T4.md`; the CLI group-list pin (list it).

## Tests to add
Each verb on a seeded world; empty output text; filters; a restricted record absent for the default viewer; no write verb exists (walk of the group's commands).

## Gates and approvals
No MCP tool, no API route.

## Acceptance
```
just check
just gate <the test paths named above and the packages the diff touches>
```
Expected: all pass; `just check` clean. Commits `P2-RT1-T4: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-RT1/T4.md` (standard report, deviations first, at most 60 lines).

## Escalation triggers
Stop and report *Blocked* if: a pasted interface and the tree disagree; a file outside Allowed paths must change (a consequential pin is the one exception, rule 12: update it, keep an old-form counterpart where the old form remains, list it); the page or command needs a word, route or client interface not named here; two attempts at the same failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
