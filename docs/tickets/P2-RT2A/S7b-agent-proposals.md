# S7b four propose tools: traveler, step record, location, offer

kind: piece | tier: builder | review: full | Branch `p2/register-rt2a-s7b` off `p2/register` (S7a merged) | Worktree `/home/user/wt/rt2a-s7b`
Size about 330 production lines, stop at 450. Gates: G3 (owner; PERMISSION DELTA). Record no approval.
Contract: ADR-0070 d7, design 4.2, 4.3. `propose_reconfigure` is NOT built (Q23): `ReconfigureTraveler` keeps its exclusion row.

## Interfaces
```python
ProposableCommand(tool: str, model: type[Command], handler, access: "user"|"controller"|"admin")  # tl_core.modules; ModuleSpec.proposable
proposals.submit(factory, *, tool, agent, command, summary) -> ProposalView  # precheck = handler as the agent, rolled back
proposals.source_for(agent)
CreateTraveler {subject_id, route_package, route_id, route_version, inputs, activity_ref?, location_ref?}
RecordStep {traveler_id, step_key, done_at?, quantity?, evidence?, assignment_id?}
SetTravelerLocation {traveler_id, location_ref 1..40}                       # from S6b
OfferAssignment {assignee_kind: person|crew, assignee_id, window_start, window_end, shift?, place?, location_ref?, lines, reassigned_from?}
# every command also: actor, source, scope, intent?. Tool shape, key resolution and `_result`: insp_tools.propose_inspection
```

## Changes
- Route `proposable`: `propose_traveler`, `propose_step_record`, `propose_traveler_location`, all access `user`. Assign:
  `propose_assignment_offer`, `user`. Tools in S7a's two files; names into `ROUTE_MCP_ACTIONS`, `ASSIGN_MCP_ACTIONS`.
- Tools take record **keys** (subject, traveler, crew), resolved under the agent viewer; unknown and hidden give one text.
- `propose_step_record` takes traveler key, step key, quantity, done_at, summary. No assignment, no evidence (an agent cannot
  upload and is in no assignee set), so a step that needs a form or photo is refused at precheck.
- `propose_assignment_offer`: `assignee` is `user:<name>` or a crew key; step lines only of one traveler; no `reassigned_from`.
- Every command row keeps `delegation: excluded:reserved`. Nothing joins `delegation_marks.toml` eligible.
- Remove `CreateTraveler`, `RecordStep`, `OfferAssignment`, `SetTravelerLocation` from `proposable_exclusions.toml`.
- New closed-list test `tests/services/test_never_delegable.py`: no module's proposable or eligible list holds confirm, refuse,
  lift, waive, hold, add, void, reconfigure, any assignment act but offer, any crew act.

## Rules (tests: `tl-mcp/tests/test_route_assign_proposals.py`)
| Rule | Fails if |
|---|---|
| each tool files a pending proposal; ledger records nothing of the command | runs at once |
| a person with the word accepts: the act happens, `recorded_by`/`offered_by` = the person | actor = agent |
| person without the module word cannot accept; an agent cannot accept | access |
| acceptor of a record proposal is then refused confirm of that step | doer set |
| hidden traveler, item or crew = made-up key, at propose and in the review queue | leak |
| offer to an agent or sim account refused at propose | assignee |
| stopped agent, queue cap, daily budget apply | bypass |
| no tool name contains confirm, accept, decline, answer, mark, done, missed, cancel, reconfigure | Sec-3 |

## Mutants (sentinel plus 5)
Reconfigure added to proposable; a row marked eligible; key resolved without the viewer; command `actor` not replaced at accept
for offers (assert offered_by); precheck skipped (plain `propose`).

## Lists to join
Every place `propose_inspection` is listed (`git grep propose_inspection -- packages tests`), `test_api_proposals.py`
agent-command count (+4, printed), pins. `tests/confidentiality/test_rt1_walk.py` asserts no route or assign command is proposed:
narrow it to the other commands (owner edit, name it).

## Gate
`just check`; `just gate` route, assign, tl-mcp, `tests/services`, `tests/tools`, rt1 walk; tl-api files (`-n 2`); `just pins`;
`just gate-pg` new tests.

## Allowed paths
`tl_mcp/{route_tools,assign_tools,identity}.py`, route and assign `module.py`, `tests/tools/proposable_exclusions.toml`, tests and
list files above, `docs/reports/P2-RT2A/S7b.md`. Not: handlers, `handlers/confirm.py`, views, viewers. Stop if a precheck fails
for a reason that needs a handler change.
