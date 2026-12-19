# P2-RT1-T5c — `dev/demos/p2_rt1_demo.py`: the clause driver

Status: staged (r5 2026-12-19; split from T5; dispatch after T5b and the whole web batch merge; the section 6 check is re-run by the round that dispatches it, and that round splits the driver in two modules, clauses 1 to 4 and 5 to 8, if the interface read shows more than about 400 lines)
Tier: haiku
Kind: ticket
Review: full
Labels: dev, demo
Depends on: T5a, T5b, T0a, T0b, T1a, T1b, T2a, T2b, T2c, T3, T4 merged.
Branch: `p2/rt1-t5c-demo-driver`
Worktree: `/home/user/wt/rt1-t5c`

## Haiku-ability check (`01-tiers.md` section 6), r5 pre-check
1 five files to read: yes. 2 every interface exists once the web batch merges: re-check at dispatch. 3 the demo script is the test (clause `PASS` lines): yes. 4 expected 380 to 450 lines in one file: item 4 may fail; the dispatching round decides the split above. 5 no Sonnet-table row: it calls existing commands and reads: yes. 6 no schema, dependency or interface change: yes. 7 yes.

## Goal
`dev/demos/p2_rt1_demo.py <publish|create|offer|record|hold|confirm|credit|hidden>`, modelled on `dev/demos/p2_mod3_demo.py` (`World` class over `TL_DB` and `TL_DEMO_URL`, `check`, `miss`, one function per clause, `ok ...` lines, last line `RESULT <line>`, exit 1 on a miss; password from `P2_RT1_PASSWORD`). Each clause checks the README demo line against the real server and ledger:
1 `publish`: the package is published (T5a); a route with a cycle, an unknown key, an unbuilt key (`labour`, `sign`) and a bad `when` is refused with the fixed texts, and the ledger length is unchanged.
2 `create`: the second seed traveler (and a third made here as `lhartmann`) holds route id, version, hash, inputs and step list with reasons; the hold inspection exists and is linked.
3 `offer`: `lhartmann` offers (web `POST .../travelers/<key>/offer`), `pnair` accepts (web), `GET /web/p/P200/my-work?today=<TODAY>` lists the three steps.
4 `record`: `pnair` records formwork by the web form (`POST .../steps/formwork/record` under the assignment); rebar from the QR card: issue a code for the traveler (`qr.issue`), `GET /web/q/<code>` shows the card and its link, then the same POST; the pour is not ready.
5 `hold`: `hsato` verifies the client hold inspection; the pour is ready; the pour is recorded with quantity and form evidence by the command (a submission and a file made through the file service: the web has no evidence capture, D32).
6 `confirm`: the doer and the assignee are refused (`! ...` texts), a controller with one of the two words is refused, `mokafor` (both words) confirms through the web confirm page with the seen ids the page showed; the assignment is Confirmed in the same unit.
7 `credit`: the IWP earned percent before and after: it moves by the weights of the confirmed steps only (formwork 15, rebar 20, embeds 5, hold 10, pour 40 by quantity); a recorded unconfirmed step moves nothing.
8 `hidden`: a reader who may not read the scope item (set its class as the walk does or use a seeded restricted item) reads no traveler, assignment, card or feed line over the web, the JSON routes and the CLI (`tl traveler show`), and each refusal equals a missing id's.

## Interfaces (pasted at dispatch from the tree)
Commands: `docs/reports/P2-RT1/S3.md`; web routes: reports T1a, T1b, T2a, T2b, T2c (paths and form fields in the tickets); CLI: report T4; card: report T3; figure: report S5. HTTP: `urllib` with a cookie jar as `p2_mod3_demo.py` does; the CSRF token from the `<meta name="csrf-token">` of the page just fetched.

## Context (read these, nothing else; at most 6 files besides AGENTS.md and the ticket)
`dev/demos/p2_mod3_demo.py` (abridged: `World`, `check`, one clause), `dev/demos/P2-RT1.sh` (T5b), `dev/seed/demo_project/route.py` (T5a), the README demo list, the reports named above (abridged).

## Allowed paths
`dev/demos/p2_rt1_demo.py` (create; or `p2_rt1_demo.py` and `p2_rt1_demo_b.py` if the dispatching round splits it), `docs/reports/P2-RT1/T5c.md`.

## Acceptance
```
just check
TL_DEMO_BACKENDS=sqlite just demo P2-RT1
```
Expected: `PASS clause 1` to `PASS clause 8`, no `DEMO FAILED`; `just check` clean. The Postgres run is the orchestrator's, at DONE. Commits `P2-RT1-T5c: <summary>`, ending with the attribution trailer the harness requires; no model names in committed files. Report `docs/reports/P2-RT1/T5c.md` (deviations first, at most 60 lines; at most 5 decisive output lines per command).

## Escalation triggers
Stop and report *Blocked* if: a pasted interface and the tree disagree; a clause needs a route, word or client interface not named here; the driver passes 450 lines; a file outside Allowed paths must change; two attempts at the same failing clause have not passed it.

## Blocked
(implementer writes here)

## Decision
D35 (STATE.md).
