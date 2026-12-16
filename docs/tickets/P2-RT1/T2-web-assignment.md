# P2-RT1-T2 — web: my work today, offer, accept, done and confirm pages

Status: staged (r1 2026-12-15, r3 note: reads through T0; the section 6 check runs in the round that dispatches it, once its interface is in the tree)
Tier: haiku
Kind: ticket
Review: full
Labels: web
Depends on: T1 merged (same router files); S3, S4, T0 (gives `list_assignments`, `get_assignment`, `my_work_today` on `WebReadClient`, D22)
Branch: `p2/rt1-t2-web-assignment`
Worktree: `/home/user/wt/rt1-t2`

## Haiku-ability check (`01-tiers.md` section 6), r1 pre-check
Items 2 (interfaces in the repo) and 3 (a test or acceptance commands) are open until the pieces named under *Depends on* merge; item 6 holds only if no new interface is needed. The dispatching round pastes the interfaces verbatim, commits the provided test or stub, and marks this file `ready`. Until then it is not dispatched.

## Goal
A signed-in person opens `GET /web/p/{project}/work/today` (my work today: the open assignments whose window holds today, with their step lines and the state of each) and an assignment page `GET /web/p/{project}/assignments/{key}`; the assignee accepts and marks done; a person with `assign.offer` offers ready steps of one traveler to a person; a controller with both words confirms with the fact ids the page showed. Every action is a POST through the command path with CSRF; a refusal is the status line.

## Interfaces
Pasted at the W3 check: `tl_mod_assign.views` (`my_work_today`, `assignment_list`, `assignment_detail`) from the S4 report; `OfferAssignment`, `AcceptAssignment`, `MarkAssignmentDone`, `ConfirmAssignment`, `CancelAssignment` as built (S3 report); T1's page helpers.

## Context (read these, nothing else; at most 6 files besides AGENTS.md and the ticket)
T1's files, `pages/forms.py` (the command path), `docs/reports/P2-RT1/{S3,S4,T1}.md` (abridged).

## Allowed paths
`packages/tl-web/src/tl_web/pages/assignments.py` (create), `routers.py` (one line), templates, `packages/tl-web/tests/test_web_assignment.py` (create, with the walk row), `docs/reports/P2-RT1/T2.md`; pins that move (list them).

## Tests to add
Offer, accept, done, confirm through the pages on both adapters' shared fixtures; confirm sends the seen fact ids of the page and is refused when a newer disagreeing fact exists; the doer and the assignee cannot confirm; an unrelated reader reads nothing; my work today lists only the reader's own; the walk row.

## Gates and approvals
Gate 8: new web routes on the `95` line at the merge.

## Acceptance
```
just check
just gate <the test paths named above and the packages the diff touches>
```
Expected: all pass; `just check` clean. Commits `P2-RT1-T2: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-RT1/T2.md` (standard report, deviations first, at most 60 lines).

## Escalation triggers
Stop and report *Blocked* if: a pasted interface and the tree disagree; a file outside Allowed paths must change (a consequential pin is the one exception, rule 12: update it, keep an old-form counterpart where the old form remains, list it); the page or command needs a word, route or client interface not named here; two attempts at the same failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
