# P2-QUAL Q3a: void an issue, the CAR hold on `close`, `propose_issue`

## Deviations
- `Issue.Voided` also declares an optional `at` (valid-time rule for module events). The handler writes only `record_id`, `reason`, `voided_by`.
- `kit.yaml`: `RaiseIssue` also gets `propose_tool: propose_issue`. The kit review list asks for it once the exclusion line is gone.
- "Record refused" holds for the first record of `close`. A step recorded before the CAR still takes a further fact (accepted); confirm and waive of `close` are refused, and so is any act that would complete the traveler (true since round 2).
- Tests outside the named files were updated for the new command, tool and word: quality, tl-mcp, tl-core access words, tl-schema, `tl-api/tests/test_commands.py` and `test_api_proposals.py`, `tl_mod_quality/testing.py` (kit case).
- `docs/reference/openapi.json` regenerated (`POST /commands/VoidIssue`).

## Built
- `VoidIssue`, `Issue.Voided`, word `quality.issue.void`; `void_traveler` cut out of `handle_void_traveler`; offer to `controller`.
- `ISSUE_SUBJECT.blockers` (one statement), index `ix_about`; `propose_issue` (`tl_mcp/issue_tools.py`); three History labels.
- About 250 hand-written production lines.

## Answers
| Point | Answer and test (`test_issue_hold.py` unless named) |
|---|---|
| Linked record classed above the root | impossible: `test_an_issue_raised_against_another_is_never_classed_above_it`; restricted root test |
| Generic links | `test_the_generic_link_commands_neither_release_nor_make_a_hold` |
| Generic void and state | `test_the_generic_commands_change_neither_an_issue_nor_its_traveler` |
| Waive, confirm, assignment on a held `close` | `test_an_open_car_holds_the_close_of_its_ncr`, `test_an_assignment_takes_no_step_of_a_held_issue` |
| Verify of a gate | `test_a_gate_after_close_is_not_verified_until_the_child_closes` |
| Kind with no `close` step | not held: `test_a_kind_with_no_close_step_is_not_held`; said in the `RaiseIssue` doc |
| One CAR one NCR, several CARs each hold | `test_every_open_car_and_ncr_holds_and_no_other_kind_does` |
| Void of the CAR releases | `test_an_open_car_holds_...[voided]`; `test_issue_void.py` |
| QUAL-Q9 | `test_qual_q9_one_person_alone_raises_waives_and_voids` |
| Agents | `tl-mcp/tests/test_issue_tools.py` |

## Mutants (on the three new test files)
Sentinel (blocker answers nothing) killed, 7 fail. 5/5 killed: status filter (5), `ncr` dropped (1), void without Open check (2), traveler not voided (1), about read as system (1). No survivor.

## Gates, round 1 (at `3e973c020`)
`just check` 0; `gate-pg` 1230 passed; `tests/kit` 329 passed. Three red runs: two tool lists (quality, route, mcp, confidentiality: 2 of 2316), one valid-time tag (tl-schema: 1), both fixed and their files rerun; the permission snapshot (dev/tests, pins: 1), since written by the orchestrator (`133dc5855`).

## Round 2 (security review)
- F1: a `close` signed or waived before the CAR let another step complete the traveler. `complete_if_finished` now refuses the completing act (`MSG_LINKED`); nothing is written. The completing confirm reads the blocker once more.
- F2: a gate verify after a void gave the voided issue a stage. The projector writes gate results to Open issues only; a Closed issue needs none, as `Inspection.Verified` is projected before the traveler completes.
- F4: deviation 3 above. F5: the two tests match the refusal text. Runbook: a Planned gate inspection of a voided issue still counts until cancelled.
- Tests: early `close` by confirm or waive, last act by confirm or waive, CAR closed or voided; one more blocker read only on completion; no blocker statement for a scope item; void then gate, also through a reinspection, with rebuild.
- Mutants: sentinel (nothing completes) killed, 14 fail; 3/3 killed: refusal dropped (9), refusal on waive only (5), status filter dropped (2).
- Gates at `b90cca340`: `just check` 0; `gate` quality, route, assign PASS, 757 passed; `gate-pg` quality, route PASS, 1254 passed, 1 skipped; `pins` PASS, 252 passed, headroom 13538.

## Needed from the orchestrator (nothing refreshed)
- Done in `133dc5855`: `dev/permissions.snapshot.json` `commands.VoidIssue` = `{"delegation": "excluded:reserved", "module": "quality", "word": "quality.issue.void"}`;
  `commands.RaiseIssue.delegation` = `"eligible"`; `proposable.RaiseIssue` = `"user"`.
- Event baseline is stale (`just compat-update`); it was before this piece and now also lacks `Issue.Voided`.
- Pins moved in this branch: webhook scenario row (`Issue.Voided`), event catalog (generated).

## Owner gates PENDING
Word `quality.issue.void`; event `Issue.Voided`; MCP allow `mcp.propose_issue`; `RaiseIssue` eligible; snapshot entries.

## Addenda (orchestrator, 2026-12-28)
- Re-check on the stronger tier: F1 and F2 closed (72 cases of order, confirm or waive, and moment of the CAR; live equals rebuild). After the merge with G3 `pass_gate` uses `coded_checklist`; 32 hold and void tests pass.
- Added here: a proposal's summary refuses control, line-break and direction characters (`services/proposals.py`), for every propose tool; the automatic summary of a chat message is one plain line.
