# P2-RT1-T2 — web: my work today, offer, accept, done and confirm pages

Status: staged (r4 2026-12-17: interfaces and pins updated; the section 6 check and `ready` come in the round that dispatches it, after T1 merges)
Tier: haiku
Kind: ticket
Review: full
Labels: web
Depends on: T1 merged (same router files and page helpers); S3, S4, T0a, T0b merged
Branch: `p2/rt1-t2-web-assignment`
Worktree: `/home/user/wt/rt1-t2`

## Haiku-ability check (`01-tiers.md` section 6)
Open until T1 merges (item 2: T1's helpers) and item 4 (five actions, two pages, tests: the dispatching round splits the confirm page from the rest if it passes 400 lines). Items 5 to 7 hold.

## Goal
`GET /web/p/{project}/work/today` (my work today: the open assignments whose window holds today, with their step lines and each line's step state) and `GET /web/p/{project}/assignments/{key}` (the card of T3 links to the traveler page, not here; this page is linked from my work today). The assignee accepts and marks done; a person with `assign.offer` offers ready steps of one traveler to a person; a controller with both words confirms with the fact ids the page showed. Every action is a POST through `tl_api.commands.run_command` with CSRF; a refusal is the status line `! <message>`.

## Interfaces (as built; re-checked against the merged T0b)
`WebReadClient`: `list_assignments(project, *, state=None, assignee=None, on=None, limit=200) -> AssignmentPage`; `get_assignment(project, key) -> AssignmentDetail`; `my_work_today(project, *, today=None) -> list[AssignmentDetail]` (the caller's own; `today` a `date`, default the server date). Row types (S4; `TYPE_CHECKING` imports from `tl_api.routes.assign`): `AssignmentRow(id, key, state, assignee_id, window_start, window_end, shift, place, traveler_key, lines_total)`; `LineRow(line_no, kind, traveler_key, step_key, step_name, step_state, text, qty, unit)`; `AssignmentDetail(row, lines, offered_by, accepted_at, done_at, confirmed_by, confirmed_at, cancel_reason, version)`; `AssignmentPage(rows, total)`. States: `Offered Accepted Done Confirmed Cancelled`. Commands (S3 report, pasted by the dispatching round): `OfferAssignment`, `AcceptAssignment`, `MarkAssignmentDone`, `ConfirmAssignment` (seen fact ids per step line), `CancelAssignment`. The seen fact ids (`Step.Recorded` event ids of each step line's attempt) are not on `StepRow` (it carries `recorders`, `done_at`, `disagrees`). Default (Q7): the confirm page reads them from the generic `WebReadClient.history(<traveler id>)`, which applies the viewer filter; the dispatching round checks that read's event shape and pastes it, or raises Q7 if it does not carry them (an additive `StepRow` field would be an S4 view change, not this ticket's).

## Traps
As T1: no `tl_mod_*` import in `tl_web`; two `PAGE_MODULES` lists; `test_web_csrf.py` finds each POST; the runbook line; the walk row is this ticket's own file (D29).

## Context (read these, nothing else; at most 6 files besides AGENTS.md and the ticket)
T1's files, `pages/forms.py` (the command path), `docs/reports/P2-RT1/{S3,S4,T1}.md` (abridged).

## Allowed paths
`packages/tl-web/src/tl_web/pages/assignments.py` (create), `routers.py` (one line), templates, `packages/tl-web/tests/test_web_assignment.py` (create, with the walk row), `tests/test_web_imports.py` list line, `docs/runbooks/web-client.md` (one line), `docs/reports/P2-RT1/T2.md`; consequential pins (list them).

## Tests to add
Offer, accept, done, confirm through the pages; confirm sends the seen fact ids of the page and is refused when a newer disagreeing fact exists; the doer and the assignee cannot confirm; an unrelated reader reads nothing; my work today lists only the reader's own; the walk row.

## Acceptance
```
uv sync --all-packages
just check
just gate packages/tl-web/tests/test_web_assignment.py packages/tl-web/tests/test_web_traveler.py packages/tl-web/tests/test_web_imports.py packages/tl-web/tests/test_web_csrf.py packages/tl-web/tests/test_declared_dependencies.py packages/tl-web/tests/test_web_auth.py
```
Expected: all pass; `just check` clean. Commits `P2-RT1-T2: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-RT1/T2.md` (deviations first, at most 60 lines).

## Gates and approvals
Gate 8: new web routes on the `95` line at the merge.

## Escalation triggers
Stop and report *Blocked* if: a pasted interface and the tree disagree; the page or command needs a word, route or client interface not named here; a file outside Allowed paths must change (a consequential pin is the one exception, rule 12); two attempts at the same failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
D22, D26, D29.
