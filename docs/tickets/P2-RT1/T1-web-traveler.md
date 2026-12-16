# P2-RT1-T1 — web traveler page: steps, states and recording a step

Status: staged (r3 2026-12-16: reads go through T0's `WebReadClient` methods, D22; the section 6 check runs in the round that dispatches it, after S4 and T0 merge)
Tier: haiku
Kind: ticket
Review: full
Labels: web
Depends on: S3, S4, T0 merged (T0 gives `WebReadClient.list_travelers` and `get_traveler`)
Branch: `p2/rt1-t1-web-traveler`
Worktree: `/home/user/wt/rt1-t1`

## Haiku-ability check (`01-tiers.md` section 6), r1 pre-check
Items 2 (interfaces in the repo) and 3 (a test or acceptance commands) are open until the pieces named under *Depends on* merge; item 6 holds only if no new interface is needed. The dispatching round pastes the interfaces verbatim, commits the provided test or stub, and marks this file `ready`. Until then it is not dispatched.

## Goal
A signed-in person opens `GET /web/p/{project}/travelers/{key}` and sees the traveler: subject, route and version, and the steps in file order with their effective state (ready, done, confirmed, held, failed), quantity against plan, the linked hold inspection and who is assigned. A step that is ready offers the step's own form (the evidence form of the route step, through `pages/forms.py`) and a plain record button for a step with none; submit runs `RecordStep` through the one command path the forms pages use. A hidden, missing or other-project traveler answers the one 404 page. A list page `GET /web/p/{project}/travelers` lists travelers (log standard of `tl_web.log`).

## Interfaces
Pasted at dispatch, verbatim from the tree: the `WebReadClient` methods of `docs/reports/P2-RT1/T0.md` and the row types of `tl_mod_route.views` (`TravelerRow`, `StepRow`, `TravelerDetail`) from `docs/reports/P2-RT1/S4.md`; `RecordStep` as built in `docs/reports/P2-RT1/S3.md`; the walk harness call from S4's report; the way `pages/forms.py` binds a form to a record and `run_command` is called.

## Context (read these, nothing else; at most 6 files besides AGENTS.md and the ticket)
`packages/tl-web/src/tl_web/pages/{forms.py,work_orders.py}`, `routers.py`, `present.py`, `reads.py`, one existing page test, the S3 and S4 reports (abridged).

## Allowed paths
`packages/tl-web/src/tl_web/pages/travelers.py` (create), `routers.py` (one line), templates it needs, `packages/tl-web/tests/test_web_traveler.py` (create; includes the confidentiality walk row for the web surface built with S4's harness: five readers, hidden equals missing), `docs/reports/P2-RT1/T1.md`; pins that move because a page exists (list them).

## Tests to add
The page renders every state; a ready step shows its form; submit writes `Step.Recorded` stamped with the session account (the body cannot set `recorded_by`); a refusal is the status line `! <message>`; CSRF refused without a token; a not-ready step offers no form and a forced POST is refused; the walk row.

## Gates and approvals
Gate 8: the new web routes are listed on the `95` line at the merge (one APPROVALS line per route pair).

## Acceptance
```
just check
just gate <the test paths named above and the packages the diff touches>
```
Expected: all pass; `just check` clean. Commits `P2-RT1-T1: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-RT1/T1.md` (standard report, deviations first, at most 60 lines).

## Escalation triggers
Stop and report *Blocked* if: a pasted interface and the tree disagree; a file outside Allowed paths must change (a consequential pin is the one exception, rule 12: update it, keep an old-form counterpart where the old form remains, list it); the page or command needs a word, route or client interface not named here; two attempts at the same failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
