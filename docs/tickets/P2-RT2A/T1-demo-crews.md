# T1 demo clauses 1 to 3: a crew does work it cannot sign

kind: ticket | tier: implementer | review: full | Branch `p2/register-rt2a-t1` off `p2/register` (S3 merged) | Worktree `/home/user/wt/rt2a-t1`
Size: at most 400 lines over the two files. Depends: S3. No production code.

## Goal
`just demo P2-RT2A` runs three clauses on SQLite and Postgres.

## Context (read these only)
`dev/demos/P2-RT1.sh` (copy its frame: backends, seed sections, sign-in, server, `CLAUSES`, `driver`), `dev/demos/p2_rt1_world.py`
(`World`, `Api`, `refused`, `ensure_iwp`, `steps_of`, `TODAY`), `dev/demos/p2_rt1_demo.py` (`publish`, `create`, `record_step`, `offer`),
`dev/demos/p2_rt1_demo_b.py` (`grant`, `confirm_post`), `dev/demos/p2_rt1_demo_c.py` (`earned`).

## Do
- `dev/demos/P2-RT2A.sh`: as `P2-RT1.sh`, clauses 1 to 3; keep the env names `P2_RT1_WORKDIR` and `P2_RT1_PASSWORD` (the world reads them);
  people signing in: mokafor, lhartmann, pnair, cbrooks, ipetrov, odoyle. Before clause 1, unprinted setup:
  `p2_rt1_demo.py publish` and `create` (they give the working traveler).
- `dev/demos/p2_rt2a_demo.py`: modes `crew`, `offer`, `sign`, each `ok ...` lines and `RESULT <line>`, re-runnable. Import from the RT-1
  drivers; do not copy them. Grant `route` and `assign` to pnair, cbrooks, ipetrov and odoyle (as `confirm` of RT-1 does), so every
  refusal below comes from the crew rule and not from a missing word.

## Calls
`POST /commands/FormCrew` with body `{scope, name: "Concrete A", members: "user:pnair,user:cbrooks,user:ipetrov", foreman: "user:pnair"}`
(use `Api.raw`: `Api.command` has its own `name` argument). `AddCrewMember|EndCrewMember {crew, member, from_day|to_day}`.
`OfferAssignment {assignee_kind: "crew", assignee_id: <crew stream_id>, window_start, window_end, lines: [{kind: "step", traveler_id, step_key}]}`
with the window yesterday to tomorrow. Accept, done and record: the web routes, as RT-1. `ConfirmStep {traveler_id, step_key, attempt,
seen_fact_event_ids}` (ids from `/records/{id}/history`, as `credit` does).

## Clauses and exact texts
| # | Must hold | Refusal text |
|---|---|---|
| 1 | mokafor forms the crew; lhartmann (no `assign.crew.manage`) is refused 403; a member `agent:bot` is refused; a `from_day` of yesterday is refused | `no such account`; `a crew change cannot be dated before today` |
| 2 | formwork and rebar offered to the crew; cbrooks cannot accept; pnair accepts; ipetrov's my-work lists both; ipetrov records formwork and rebar under it; odoyle citing it is refused | `only the crew's foreman may accept it`; `that assignment does not give this person this step` |
| 3 | while open, mokafor's `ConfirmStep` of rebar is refused; cbrooks marks done; mokafor ends cbrooks (`to_day` today); cbrooks (removed) and pnair are refused at the assignment confirm; an outsider (mokafor) confirms; the IWP earned percent is higher than before | `this step is on an assignment; confirm the assignment`; `the person who did the work may not confirm it` |
Each refusal writes no event (compare `world.events()`). In clause 3, cbrooks' `ConfirmStep` of rebar, before the assignment confirm, gives
`the person a step was assigned to may not confirm it`.

## Hidden records
Clause 9 of the increment (hidden equals missing) is not in this ticket.

## Tests
The demo is the test.
| Rule | The demo fails if |
|---|---|
| crew formed by the controller only | the planner's call succeeds |
| foreman accepts | cbrooks' accept succeeds |
| only the crew records | odoyle's record succeeds |
| removed member stays barred | cbrooks' confirm succeeds |
| earned moves on confirm only | the percent moves earlier or not at all |

## Mutants
None (no production code).

## Gate
`just check`; `just demo P2-RT2A` (both databases); `just demo P2-RT1` still passes. No list to join.

## Allowed paths
`dev/demos/P2-RT2A.sh`, `dev/demos/p2_rt2a_demo.py`, `docs/reports/P2-RT2A/T1.md`.

## Escalation
A command answers differently from the table: stop, report Blocked with the call and the answer. Do not change the expected text to pass.
