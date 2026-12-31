# T5 demo clauses 4 to 6: decline and counter, on the way to confirm, missed and reassigned

kind: ticket | tier: implementer | review: full | Branch `p2/register-rt2a-t5` off `p2/register` (S10, T3a, T3b merged) | Worktree `/home/user/wt/rt2a-t5`
Size at most 400 lines over the two files. No production code.

## Goal
`just demo P2-RT2A` runs six clauses on SQLite and Postgres.

## Context (read these only)
`dev/demos/P2-RT2A.sh`, `dev/demos/p2_rt2a_demo.py` (`post`, `refused_json`, `refused_web`, `crew_id`), `p2_rt1_demo.py`
(`record_step`, `run_clause`), `p2_rt1_demo_b.py` (`grant`, `confirm_post`, `status_of`, `DOER_TEXT`), `p2_rt1_demo_c.py`
(`earned`), `p2_rt1_world.py` (`World`, `assignment_key`, `steps_of`, `TODAY`).

## Do
- `P2-RT2A.sh`: `CLAUSES` default `1 2 3 4 5 6` (check and usage lines too); add `hsato` to the sign-in loop; clauses 4 to 6 call
  `p2_rt2a_demo_b.py` modes `negotiate`, `field`, `missed`; header comment says what each proves.
- `dev/demos/p2_rt2a_demo_b.py`: import, do not copy. Each mode re-runnable, `ok ...` lines and `RESULT`. All acts of the assignee and
  the offerer go through the web forms (`/web/p/{PROJECT}/assignments/{akey}/<verb>`); offers through `OfferAssignment` except the reassignment.
- `spare`: the second traveler of the project by key (seeded with no assignment; check `formwork` and `rebar` are `ready`). `akey` of a new offer: the newest
  assignment of the step, not `assignment_key` (it returns the oldest).

## Clauses
| # | Steps | Refusal text (no event written) |
|---|---|---|
| 4 | embeds (working traveler) offered to `cbrooks`, window yesterday to tomorrow; cbrooks declines. Offered to `ipetrov`; he counters (today to today+2, shift `night`); he tries to answer (he holds controller); `lhartmann` accepts: Accepted, new window | `someone the work was offered to may not decide that` |
| 5 | `mokafor` raises a blocking `start` constraint on that assignment (`RaiseConstraint {subject, phase, severity, category: "other", owner: "user:mokafor"}`); on the way refused; `ClearConstraint`; on the way; on site; ipetrov records embeds under it; marks done; `mokafor` confirms on the confirm page; the IWP earned percent is higher | `no_open_blocking_constraints` |
| 6 | a) spare `rebar` to the crew, window yesterday to today+2, `pnair` accepts; `lhartmann` marks missed: refused. b) spare `formwork` to the crew, window today-3 to today-2, `pnair` accepts. `pnair` marks missed: refused. `hsato`, given `assign` role `user` by the driver, refused. `lhartmann` marks b Missed. Offer again from the page (`GET .../travelers/{spare}/offer?from={akey}`, post with its `replaces`, window yesterday to tomorrow) to `odoyle`; he accepts, records formwork, marks done. `pnair` confirm refused; `mokafor` confirms | a `the window has not ended yet`; b `someone the work was offered to may not decide that`, `only the person who offered the work or a controller may do that`; confirm: `DOER_TEXT` |

## Tests
The demo is the test.
| Rule | Fails if |
|---|---|
| decline frees the step | the second offer of embeds is refused |
| assignee cannot answer | ipetrov's answer is accepted |
| start constraint holds on the way | the post succeeds |
| missed waits for the window | a is marked missed |
| old crew cannot sign reassigned work | pnair's confirm succeeds |

## Mutants
None.

## Gate
`just check`; `just demo P2-RT2A`; `just demo P2-RT1`; `just gate dev/tests`. No list to join.

## Allowed paths
`dev/demos/P2-RT2A.sh`, `dev/demos/p2_rt2a_demo_b.py`, `docs/reports/P2-RT2A/T5.md`.

## Stop
A command answers other than the table, `hsato` already holds more than `user` on assign, or no spare traveler has both steps `ready`:
report Blocked with the call and the answer. Do not change an expected text to pass.
