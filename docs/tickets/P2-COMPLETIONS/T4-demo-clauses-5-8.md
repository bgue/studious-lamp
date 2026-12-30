# P2-COMPLETIONS-T4 — demo script and driver, clauses 5 to 8

Status: ready
Tier: implementer | kind: ticket | review: full
Labels: tests
Depends on: S4a, S5, T2 merged; S4b merged. Branch: `p2/register-comp-t4`

## Goal
`just demo P2-COMPLETIONS` runs eight clauses on SQLite and Postgres: the holds, the signature by a second person, the
certificate page, and an agent's two proposals. No product code changes.

## Refusal texts and words (checked in the code at planning; copy, do not guess)
| Text | Where |
|---|---|
| `this step waits for a linked record to be closed` (409) | `tl_mod_route/errors.py` `MSG_LINKED` |
| `the person who did a step may not confirm it` (403) | same file, `MSG_DOER` |
| `this step needs a sign-off word you do not hold` (403) | same file, `MSG_SIGN` |
| `{number} is already in subsystem {key}` | `tl_mod_completions/errors.py` `MSG_IN_SUBSYSTEM` |
| `agents propose record changes through MCP (P0-I6 D4); a human accepts them` (403) | `p2_qual_demo.py` `MSG_AGENT_WRITE` |
| Check labels, in order: `Every tag and item can be checked`, `Tags in the subsystem`, `Tags replaced or deleted`, `ITRs complete`, `Category A items open`, `Walkdown has no failed answer` | `tl_mod_completions/holds.py` `_LABELS` |

A confirm asks in this order: sign word, then hold, then doer. Words: `completions.cert.sign` is held only with the
`completions` role `superuser`. `lhartmann` does not hold it.

## The page [S4b]
`tl completions show 200-01 --project P200 --json` as `cbrooks` prints one line starting with `{`; its `sections` is a
list of `{name, heading, note, columns, rows}`. Read only these:
- `before-mc`, columns `Check, State, Count, Items`: State `ok` or `blocked`; Count `11 of 12`, a number or `n/a`; Items a
  text holding the keys (test with `in`). The row `Every tag and item can be checked` is absent while it is ok.
- `certificate`, columns `Step, Fact, Value`: facts `Recorded by`, `Signed by`, `Signed on`, `Changed since signing`,
  `Open now`. Values: display names (`Priya Nair`, `Hana Sato`), `no change` or `removed: <number>`, a number.

## Facts
- Forms and answers (all `yes` to pass): `itr-pump-a01` as in the driver; `itr-pump-a02` as in the driver;
  `itr-motor-a01` = `nameplate_matches, earthing_connected, terminations_complete`; `itr-valve-a01` =
  `tag_matches, flow_direction_correct, accessible`; `mc-walkdown` = `boundary_checked`; `deficiency-fix` = `done` (text).
- Steps: `itr-pump` `a-install` (`itr-pump-a01`), `a-align` (`itr-pump-a02`); `itr-motor` and `itr-valve-manual`
  `a-install`. The turnover traveler of `200-01` has the one step `mc`.
- After clause 4 the first pump's `a-align` is confirmed and `a-install` is `ready` at attempt 2.
- `Step.Recorded` carries `attempt` in its payload: `fact_ids` takes the attempt and returns that attempt's events.
- Commands: `RaisePunchItem(subject, category, from_record_id)`, `ClearPunchItem(punch_item, note)`,
  `VerifyPunchItem(punch_item)` (not the clearer), `RaiseIssue(issue_type="deficiency", title, about_id, category="A")`,
  `RemoveMembers(system, tags, reason)`, `RefuseStep(traveler_id, step_key, attempt, reason)`.
- A deficiency needs `schema/fixtures/packages/co.acme.quality-routes@1.2.0.yaml` published and adopted, as clause 1 does
  its package. It closes by: `SubmitForm` `deficiency-fix` about the issue (`lhartmann`); `record` `fix` (`lhartmann`),
  `sign` `fix` (`hsato`), `record` `verify` (`hsato`), `sign` `verify` (`lhartmann`); `record` and `sign` are imported from
  `p2_qual_demo` (lines 157 to 180).
- Agent: account, grant and token as `P2-QUAL.sh` lines 124 to 127 (`P2_QUAL_AGENT_TOKEN`); `agent_session`,
  `agent_call`, `agent_api` are imported from `p2_qual_demo`. A proposal is accepted with
  `world.api("cbrooks").raw("POST", f"/proposals/{id}/accept", b"{}", "application/json")`, answer `status accepted`.
- Tools: `propose_system(project, kind, key, title, parent_key)`, `propose_members(project, system_key, tags)`,
  `list_register(project, register="systems")`, `get_register_record(project, register="systems", key)`.

## Context (read these, nothing else)
- `dev/demos/P2-COMPLETIONS.sh`, `dev/demos/p2_completions_demo.py`
- `dev/demos/p2_qual_demo.py` lines 150 to 195 and 570 to 660
- `dev/demos/P2-QUAL.sh` lines 112 to 142
- `packages/tl-mcp/src/tl_mcp/kit_tools.py` lines 75 to 135
may explore: (none)

## Allowed paths
`dev/demos/P2-COMPLETIONS.sh`, `dev/demos/p2_completions_demo.py`, `docs/reports/P2-COMPLETIONS/T4.md` (create).
Not any package, not the model or drawing viewers, not `packages/tl-web/tests/test_web_imports.py`.

## Steps
1. Script: clauses 1 to 8 (`CLAUSES` default and pattern); modes add `holds sign certificate agent`; add the grant
   `hsato:completions` (`hsato` is the signer, the demo's commissioning manager); add the agent `triage` with `--module '*'
   --role user` and its token, unset after the run. Update the header lines.
2. Driver, mode `holds` (5):
   - Confirm every ITR step of the 13 tags that is not confirmed, except the first pump's `a-install`: `hsato` submits and
     records, `lhartmann` confirms (14 steps; one loop).
   - The failed ITR: `hsato` submits `itr-pump-a01` with `grouting_complete` = `no` and records `a-install` (attempt 2);
     `lhartmann` refuses it. Check: attempt 3, `ready`.
   - `cbrooks` raises a category A punch item on `200-01` and a category A deficiency on the first motor of the 13 (publish
     and adopt the quality routes first).
   - `pnair` submits `mc-walkdown` (`yes`) on the turnover traveler; `RecordStep` of `mc` is refused with `MSG_LINKED`,
     no event.
   - Page [S4b]: `Tags in the subsystem` ok `13`; `Tags replaced or deleted` ok; `ITRs complete` blocked `11 of 12`, items
     hold the pump's number; `Category A items open` blocked `2`, items hold both keys; `Walkdown has no failed answer` ok.
3. Mode `sign` (6):
   - `hsato` submits and records the first pump's `a-install` (all `yes`, attempt 3); `lhartmann` confirms it.
   - Punch: `cbrooks` clears, `hsato` verifies. Deficiency: the walk above. Page: `ITRs complete` `12 of 12`, every row ok.
   - `pnair` submits `mc-walkdown` with `no` and records `mc` (allowed). `hsato` confirm: `MSG_LINKED`. Page: the walkdown
     row blocked. `hsato` refuses it with a reason.
   - `pnair` submits `yes` and records `mc` (attempt 2). `pnair` confirm: `MSG_DOER`. `lhartmann` confirm: `MSG_SIGN`.
     `hsato` confirms. Check the turnover traveler's record status is `Complete`. Every refusal writes no event.
4. Mode `certificate` (7), page as `cbrooks`:
   - `Recorded by` Priya Nair, `Signed by` Hana Sato, `Signed on` not empty, `Changed since signing` `no change`, `Open now` `0`.
   - `cbrooks` raises a category A punch item on a pump of the 13: `Open now` `1`, `Signed by` unchanged.
   - `cbrooks` removes the vessel with a reason: `Changed since signing` is `removed: <number>`.
5. Mode `agent` (8):
   - Tools of the agent holding `system` or `member` in the name: exactly `propose_members`, `propose_system`. No tool has
     `sign`, `confirm`, `verify` or `waive` as a word of its name (split on `_`).
   - `propose_system` (`subsystem`, `200-03`, parent `200`): pending, no record `200-03`. `cbrooks` accepts; the
     subsystem and its turnover traveler exist.
   - `propose_members` of the fifth pump (in `200-02`) fails with `already in subsystem 200-02`, no new proposal.
   - `propose_members` of two tags of area 200 that have no module link: pending, no link; `cbrooks` accepts; 2 links.
   - `list_register` shows `200`, `200-01`, `200-02`, `200-03`; `get_register_record` reads `200-01`.
   - The agent's `ConfirmStep` over the API answers 403 `agent_must_propose` with its text, no event.

## Acceptance
```
just check
just demo P2-COMPLETIONS
CLAUSES="1 2 3 4 5" TL_DEMO_BACKENDS=sqlite just demo P2-COMPLETIONS
```
Expected: 8 `PASS clause` lines for each database and the closing line; no server, database or work file survives.

## Tests to add
None: the demo is the test.

## Report requirements
`docs/templates/haiku-report.md`, with the `PASS` lines and the run time of each database.

## Escalation triggers
- Stop and report *Blocked* if a command refuses where this ticket says it succeeds, or the reverse: quote the command and
  the text. Do not change a grant beyond the two named, a route, a form or a product file to make it pass.
- Stop if the page's section names, columns or values differ from the block [S4b]: quote what it printed.
- Stop past 1150 lines of the two files together (they have 593 now).

## Blocked

## Decision
Orchestrator, 2026-12-30: the lines marked [S4b] are confirmed against `sections.py` at `ee7b1eed8`. A table with no row is
left out of `sections`. Work starts on the S4b branch while it is in review; the merge waits for S4b.
