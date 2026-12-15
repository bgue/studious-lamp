# P2-RT1-T5 — generator section, seeds and `dev/demos/P2-RT1.sh`

Status: staged (r1 2026-12-15; the section 6 check runs in the round that dispatches it, once its interface is in the tree)
Tier: haiku
Kind: ticket
Review: full
Labels: dev, demo
Depends on: S1 to S5, T1 to T4 merged
Branch: `p2/rt1-t5-demo-seed`
Worktree: `/home/user/wt/rt1-t5`

## Haiku-ability check (`01-tiers.md` section 6), r1 pre-check
Items 2 (interfaces in the repo) and 3 (a test or acceptance commands) are open until the pieces named under *Depends on* merge; item 6 holds only if no new interface is needed. The dispatching round pastes the interfaces verbatim, commits the provided test or stub, and marks this file `ready`. Until then it is not dispatched.

## Goal
`dev/seed/demo_project/` gains a route section (the package published, a concrete scope item in an IWP, a traveler, an assignment) and `just demo P2-RT1` runs the eight clauses of the README against both backends with a driver script (`dev/demos/p2_rt1_demo.py`).

## Interfaces
Pasted at the check: the commands as built (S3 report), the web routes as built (T1, T2), the S5 figure call, the seed generator section pattern (`dev/seed/demo_project/quality.py`), the driver pattern (`dev/demos/p2_mod3_demo.py`).

## Context (read these, nothing else; at most 6 files besides AGENTS.md and the ticket)
`dev/demos/P2-MOD3.sh`, `dev/demos/p2_mod3_demo.py` (abridged), `dev/seed/demo_project/quality.py`, the README demo list, the reports of S3 to S5, T1 to T4 (abridged).

## Allowed paths
`dev/demos/P2-RT1.sh`, `dev/demos/p2_rt1_demo.py` (create), `dev/seed/demo_project/route.py` (create) and its registration line, the seed-count pins (list them), `docs/reports/P2-RT1/T5.md`.

## Tests to add
The demo script is the test: clause output lines `PASS <n>`; the seed test counts the new rows.

## Gates and approvals
Expected to split at the section 6 check into seed, script and driver tickets (4 files, about 400 lines each at most), as P2-MOD3 T7 did.

## Acceptance
```
just check
just gate <the test paths named above and the packages the diff touches>
```
Expected: all pass; `just check` clean. Commits `P2-RT1-T5: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-RT1/T5.md` (standard report, deviations first, at most 60 lines).

## Escalation triggers
Stop and report *Blocked* if: a pasted interface and the tree disagree; a file outside Allowed paths must change (a consequential pin is the one exception, rule 12: update it, keep an old-form counterpart where the old form remains, list it); the page or command needs a word, route or client interface not named here; two attempts at the same failing test have not passed it.

## Blocked
(implementer writes here)

## Decision
(supervisor or orchestrator writes here)
